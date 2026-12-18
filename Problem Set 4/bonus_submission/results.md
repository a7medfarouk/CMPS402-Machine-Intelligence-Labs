# LunarLander DQN results

- Chosen configuration (best validation mean): `base` (epsilon decay 12,000 steps)
- Validation mean return, `base`: 74.5
- Validation mean return, `slow`: 59.6
- Held-out seeds: 5000-5019 (20 seeds)
- Greedy DQN mean return: 41.6 (success >= 200 on 0%)
- Uniform-random mean return: -160.9
- Clips on seed 5000: early (step 12,000) return 33.7, late (step 60,000) return 65.5
