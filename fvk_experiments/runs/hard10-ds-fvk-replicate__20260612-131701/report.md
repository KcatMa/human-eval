# hard10-ds-fvk-replicate

- arm: **fvk-replicate**  model: `deepseek-v4-pro` (deepseek)
- dataset: humaneval-plus  tasks: 10  samples/task: 10
- contaminated samples: 4

## pass@k

| metric | value |
|---|---|
| pass@1 | 0.960 (v1: 0.870) |
| pass@5 | 1.000 (v1: 0.998) |
| pass@10 | 1.000 (v1: 1.000) |

solved-at-least-once: 10/10

## per task (correct/n)

| task | c/n |
|---|---|
| HumanEval/47 | 10/10 |
| HumanEval/59 | 10/10 |
| HumanEval/81 | 10/10 |
| HumanEval/86 | 10/10 |
| HumanEval/102 | 10/10 |
| HumanEval/116 | 6/10 |
| HumanEval/124 | 10/10 |
| HumanEval/127 | 10/10 |
| HumanEval/130 | 10/10 |
| HumanEval/163 | 10/10 |
