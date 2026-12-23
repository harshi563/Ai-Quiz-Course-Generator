import copy
import random

from backend.models import BanditArmStats, BanditDecision, Difficulty, TopicMastery

ARMS: tuple[Difficulty, ...] = ("Beginner", "Intermediate", "Advanced")

# Domain-informed Beta(alpha, beta) priors per learner context
DEFAULT_CONTEXT_PRIORS: dict[str, dict[str, list[float]]] = {
    "cold_start": {
        "Beginner": [3.0, 1.0],
        "Intermediate": [1.5, 1.5],
        "Advanced": [1.0, 3.0],
    },
    "struggling": {
        "Beginner": [4.0, 1.0],
        "Intermediate": [1.2, 2.2],
        "Advanced": [1.0, 4.0],
    },
    "developing": {
        "Beginner": [1.5, 2.0],
        "Intermediate": [3.5, 1.0],
        "Advanced": [1.5, 2.0],
    },
    "proficient": {
        "Beginner": [1.0, 3.0],
        "Intermediate": [2.0, 1.5],
        "Advanced": [4.0, 1.0],
    },
}


def default_bandit_contexts() -> dict[str, dict[str, list[float]]]:
    return copy.deepcopy(DEFAULT_CONTEXT_PRIORS)


def determine_context(
    attempts: list[dict], topic: str = ""
) -> tuple[str, float | None, int]:
    """
    Classifies the learner's context for a topic (or overall if topic is blank).
    Returns (context_name, weighted_avg_percent, matching_attempt_count).
    """
    clean_topic = topic.strip().lower()
    if clean_topic:
        matched = [
            a
            for a in attempts
            if a.get("topic", "").strip().lower() == clean_topic
            or clean_topic in a.get("topic", "").strip().lower()
        ]
    else:
        matched = list(attempts)

    if not matched:
        return "cold_start", None, 0

    # Attempts are ordered newest -> oldest; weight recent attempts higher
    recent = matched[:5]
    weights = [1.0 / (idx + 1) for idx in range(len(recent))]
    weighted_avg = sum(
        a.get("percent", 0) * w for a, w in zip(recent, weights)
    ) / sum(weights)
    weighted_avg = round(weighted_avg, 1)

    if weighted_avg < 60.0:
        return "struggling", weighted_avg, len(matched)
    if weighted_avg < 80.0:
        return "developing", weighted_avg, len(matched)
    return "proficient", weighted_avg, len(matched)


def get_context_posteriors(
    bandit_state: dict | None, context: str
) -> list[BanditArmStats]:
    contexts = (bandit_state or {}).get("contexts") or DEFAULT_CONTEXT_PRIORS
    arm_map = contexts.get(context) or DEFAULT_CONTEXT_PRIORS["cold_start"]

    stats: list[BanditArmStats] = []
    for arm in ARMS:
        alpha, beta = arm_map.get(arm, [1.0, 1.0])
        expected = round(alpha / (alpha + beta), 3)
        stats.append(
            BanditArmStats(
                arm=arm,
                alpha=round(alpha, 3),
                beta=round(beta, 3),
                expected_reward=expected,
            )
        )
    return stats


def thompson_select_difficulty(
    bandit_state: dict | None,
    attempts: list[dict],
    topic: str = "",
) -> tuple[BanditDecision, float | None, int, list[BanditArmStats]]:
    """
    Runs Contextual Thompson Sampling:
    1. Detects learner context (cold_start / struggling / developing / proficient)
    2. Samples theta_a ~ Beta(alpha_a, beta_a) for each difficulty arm
    3. Selects argmax_a theta_a
    """
    context, topic_avg, count = determine_context(attempts, topic=topic)
    posteriors = get_context_posteriors(bandit_state, context)

    sampled_scores: dict[str, float] = {}
    for stat in posteriors:
        theta = random.betavariate(max(0.1, stat.alpha), max(0.1, stat.beta))
        sampled_scores[stat.arm] = round(theta, 4)

    chosen: Difficulty = max(ARMS, key=lambda arm: sampled_scores[arm])

    avg_label = f"{topic_avg}% recent avg across {count} attempt(s)" if topic_avg is not None else "no prior attempts on this topic"
    reason = (
        f"Selected {chosen} via Contextual Thompson Sampling "
        f"(context={context}, {avg_label}, θ={sampled_scores[chosen]:.3f})."
    )

    decision = BanditDecision(
        context=context,
        chosen_difficulty=chosen,
        sampled_scores=sampled_scores,
        reason=reason,
    )
    return decision, topic_avg, count, posteriors


def compute_zpd_reward(difficulty: str, percent: int) -> float:
    """
    Zone-of-Proximal-Development (ZPD) reward in [0.05, 1.0]:
    - Optimal challenge is ~65%–85% (high learning gain without frustration or triviality).
    - Scoring >= 90% on Beginner yields moderate reward (0.45) so the bandit learns to advance to Intermediate.
    - Scoring >= 85% on Advanced yields full mastery reward (1.0).
    - Scoring < 60% yields low reward proportional to score (difficulty may be too high).
    """
    if difficulty == "Advanced" and percent >= 80:
        return 1.0
    if difficulty == "Beginner" and percent >= 90:
        return 0.45
    if difficulty == "Intermediate" and percent >= 90:
        return 0.65
    if 60 <= percent <= 89:
        # Peak around 75%
        reward = 1.0 - abs(percent - 75) / 100.0
        return round(max(0.75, min(1.0, reward)), 3)
    return round(max(0.05, (percent / 100.0) * 0.65), 3)


def update_bandit_contexts(
    bandit_state: dict | None,
    context: str,
    difficulty: str,
    reward: float,
) -> dict:
    contexts = copy.deepcopy(
        (bandit_state or {}).get("contexts") or DEFAULT_CONTEXT_PRIORS
    )
    if context not in contexts:
        contexts[context] = copy.deepcopy(DEFAULT_CONTEXT_PRIORS["cold_start"])
    if difficulty not in contexts[context]:
        contexts[context][difficulty] = [1.0, 1.0]

    alpha, beta = contexts[context][difficulty]
    contexts[context][difficulty] = [
        round(alpha + reward, 3),
        round(beta + (1.0 - reward), 3),
    ]
    return contexts


def analyze_topic_mastery(attempts: list[dict]) -> tuple[list[TopicMastery], list[str]]:
    """
    Aggregates attempts by topic and flags weak topics (< 70% average or < 65% latest score).
    """
    grouped: dict[str, list[dict]] = {}
    for a in attempts:
        topic = (a.get("topic") or "General").strip()
        grouped.setdefault(topic, []).append(a)

    mastery_list: list[TopicMastery] = []
    weak_topics: list[str] = []

    for topic, items in grouped.items():
        avg_pct = round(
            sum(item.get("percent", 0) for item in items) / len(items), 1
        )
        latest_pct = int(items[0].get("percent", 0))
        last_diff = str(items[0].get("difficulty", "Beginner"))

        if avg_pct < 70.0 or latest_pct < 65:
            status = "Weak"
            weak_topics.append(topic)
        elif avg_pct < 85.0:
            status = "Developing"
        else:
            status = "Mastered"

        mastery_list.append(
            TopicMastery(
                topic=topic,
                attempts_count=len(items),
                avg_percent=avg_pct,
                latest_percent=latest_pct,
                last_difficulty=last_diff,
                status=status,
            )
        )

    mastery_list.sort(key=lambda m: (m.avg_percent, -m.attempts_count))
    return mastery_list, weak_topics