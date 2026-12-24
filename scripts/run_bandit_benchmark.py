import json
import random
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.bandit import (  # noqa: E402
    ARMS,
    compute_zpd_reward,
    default_bandit_contexts,
    determine_context,
    thompson_select_difficulty,
    update_bandit_contexts,
)

# Simulated student profiles: (mean_score_percent, std_dev) for each difficulty, plus ideal target arm
STUDENT_PROFILES = {
    "Struggling": {
        "target_arm": "Beginner",
        "scores": {
            "Beginner": (74.0, 8.0),
            "Intermediate": (46.0, 10.0),
            "Advanced": (22.0, 8.0),
        },
    },
    "Developing": {
        "target_arm": "Intermediate",
        "scores": {
            "Beginner": (94.0, 4.0),
            "Intermediate": (76.0, 8.0),
            "Advanced": (48.0, 10.0),
        },
    },
    "Proficient": {
        "target_arm": "Advanced",
        "scores": {
            "Beginner": (98.0, 2.0),
            "Intermediate": (93.0, 4.0),
            "Advanced": (84.0, 6.0),
        },
    },
}


def sample_student_score(rng: random.Random, profile_name: str, difficulty: str) -> int:
    mean, std = STUDENT_PROFILES[profile_name]["scores"][difficulty]
    raw = round(rng.gauss(mean, std))
    return max(0, min(100, raw))


def simulate_policy(
    policy: str,
    students_per_profile: int = 50,
    quizzes_per_student: int = 20,
    seed: int = 42,
) -> dict:
    random.seed(seed)
    score_rng = random.Random(seed + 100)

    per_profile = {}
    all_rewards = []
    all_matches = []
    all_frustrations = []

    for profile_name, cfg in STUDENT_PROFILES.items():
        target_arm = cfg["target_arm"]
        rewards = []
        matches = []
        frustrations = []

        for _ in range(students_per_profile):
            attempts = []
            bandit_state = {"contexts": default_bandit_contexts()}

            for _ in range(quizzes_per_student):
                if policy == "thompson_bandit":
                    decision, _, _, _ = thompson_select_difficulty(
                        bandit_state=bandit_state,
                        attempts=attempts,
                        topic="General",
                    )
                    chosen_diff = decision.chosen_difficulty
                    ctx = decision.context
                else:
                    chosen_diff = score_rng.choice(ARMS)
                    ctx = determine_context(attempts, topic="General")[0]

                score_pct = sample_student_score(score_rng, profile_name, chosen_diff)
                reward = compute_zpd_reward(chosen_diff, score_pct)

                rewards.append(reward)
                matches.append(1 if chosen_diff == target_arm else 0)
                frustrations.append(1 if score_pct < 55 else 0)

                # Newest attempt goes first, matching MongoDB descending order
                attempts.insert(
                    0,
                    {"topic": "General", "difficulty": chosen_diff, "percent": score_pct},
                )

                if policy == "thompson_bandit":
                    bandit_state["contexts"] = update_bandit_contexts(
                        bandit_state=bandit_state,
                        context=ctx,
                        difficulty=chosen_diff,
                        reward=reward,
                    )

        n = len(rewards)
        per_profile[profile_name] = {
            "target_difficulty": target_arm,
            "avg_zpd_reward": round(sum(rewards) / n, 3),
            "target_match_rate_percent": round((sum(matches) / n) * 100, 1),
            "frustration_rate_percent": round((sum(frustrations) / n) * 100, 1),
        }
        all_rewards.extend(rewards)
        all_matches.extend(matches)
        all_frustrations.extend(frustrations)

    total = len(all_rewards)
    return {
        "policy": policy,
        "total_simulated_quizzes": total,
        "overall_avg_zpd_reward": round(sum(all_rewards) / total, 3),
        "overall_target_match_rate_percent": round((sum(all_matches) / total) * 100, 1),
        "overall_frustration_rate_percent": round((sum(all_frustrations) / total) * 100, 1),
        "by_profile": per_profile,
    }


def main():
    random_res = simulate_policy("random_baseline")
    bandit_res = simulate_policy("thompson_bandit")

    summary = {
        "students_per_profile": 50,
        "quizzes_per_student": 20,
        "random_baseline": random_res,
        "thompson_bandit": bandit_res,
    }

    out_path = ROOT_DIR / "scripts" / "bandit_benchmark_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=" * 68)
    print("Adaptive Bandit vs. Random Baseline (150 simulated students x 20 quizzes)")
    print("=" * 68)
    for label, res in [("Random Choice", random_res), ("Thompson Bandit", bandit_res)]:
        print(
            f"{label:16s} | Avg Reward: {res['overall_avg_zpd_reward']:.3f} | "
            f"Right Difficulty: {res['overall_target_match_rate_percent']:5.1f}% | "
            f"Frustration (<55%): {res['overall_frustration_rate_percent']:5.1f}%"
        )
    print("-" * 68)
    print("Breakdown by Student Type (Thompson Bandit):")
    for profile, stats in bandit_res["by_profile"].items():
        print(
            f"  {profile:12s} (ideal={stats['target_difficulty']:12s}) -> "
            f"Match: {stats['target_match_rate_percent']:5.1f}% | "
            f"Avg Reward: {stats['avg_zpd_reward']:.3f} | "
            f"Frustration: {stats['frustration_rate_percent']:5.1f}%"
        )
    print(f"\nSaved results to: {out_path}")
    print("=" * 68)


if __name__ == "__main__":
    main()