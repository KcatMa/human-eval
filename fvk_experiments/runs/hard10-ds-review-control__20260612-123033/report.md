# hard10-ds-review-control

- arm: **review-control**  model: `deepseek-v4-pro` (deepseek)
- dataset: humaneval-plus  tasks: 10  samples/task: 10
- contaminated samples: 4

## pass@k

| metric | value |
|---|---|
| pass@1 | 0.960 (v1: 0.830) |
| pass@5 | 1.000 (v1: 0.900) |
| pass@10 | 1.000 (v1: 0.900) |

solved-at-least-once: 10/10

## per task (correct/n)

| task | c/n |
|---|---|
| HumanEval/47 | 10/10 |
| HumanEval/59 | 10/10 |
| HumanEval/81 | 10/10 |
| HumanEval/86 | 10/10 |
| HumanEval/102 | 10/10 |
| HumanEval/116 | 8/10 |
| HumanEval/124 | 10/10 |
| HumanEval/127 | 10/10 |
| HumanEval/130 | 9/10 |
| HumanEval/163 | 9/10 |
