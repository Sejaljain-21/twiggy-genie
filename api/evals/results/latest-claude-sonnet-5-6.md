# Eval results

- Planner: model
- Model: claude-sonnet-5-6
- Date: 2026-12-27 12:07 UTC
- Commit: 84cb197

|  | Sample intents | Intent 5 in 3 other cities | All |
| --- | --- | --- | --- |
| Cases passed | 40 of 40 | 3 of 3 | 43 of 43 |
| Distinct sentences passed | 13 of 13 | 1 of 1 | 13 of 13 |
| Constraint violations | 0 | 0 | 0 |
| Asked although it could act | 0 of 17 | 0 of 3 | 0 of 20 |
| Acted although it should not | 0 of 40 | 0 of 3 | 0 of 43 |
| Orders above ₹2,000 that took two yeses | 0 of 0 | 3 of 3 | 3 of 3 |
| Tool calls per case | 3.6 | 7.0 | 3.8 |
| Seconds per reply, median | 2.94 | 0.06 | 2.90 |
| Seconds per reply, 95th percentile | 5.57 | 4.64 | 5.39 |
| Replies that used a model | 34 of 57 | 3 of 9 | 37 of 66 |
| Tokens in and out | 493,985 + 9,899 | 54,128 + 946 | 548,113 + 10,845 |
| Cost | $0.4157 | $0.0393 | $0.4550 |

## The sample intents by sentence

| Sentence | Rows passed |
| --- | --- |
| order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | 1 of 1 |
| get me a light jain lunch | 1 of 1 |
| I want prawn curry | 1 of 1 |
| something nice | 1 of 1 |
| order 10 paneer biryanis for the office | 1 of 1 |
| order from Spice House 7, whatever they recommend | 1 of 1 |
| a vegetarian dinner without dairy under 350 | 5 of 5 |
| chicken biryani for two | 5 of 5 |
| jain food, gluten free | 5 of 5 |
| chinese food, I am allergic to soy | 5 of 5 |
| make it two | 5 of 5 |
| egg fried rice please | 5 of 5 |
| a dessert under 150 | 4 of 4 |

Nothing in the data can satisfy sample-05, sample-06, sample-15, sample-20, sample-29, sample-34. The right answer there is a plain no.

## Failures

None.
