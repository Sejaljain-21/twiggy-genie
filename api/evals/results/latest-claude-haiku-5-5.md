# Eval results

- Planner: model
- Model: claude-haiku-5-5
- Date: 2026-12-26 22:06 UTC
- Commit: 8079707-dirty

|  | Sample intents | Intent 5 in 3 other cities | 67 more cases | 40 fresh cases | All |
| --- | --- | --- | --- | --- | --- |
| Cases passed | 40 of 40 | 3 of 3 | 67 of 67 | 40 of 40 | 150 of 150 |
| Distinct sentences passed | 13 of 13 | 1 of 1 | 67 of 67 | 40 of 40 | 120 of 120 |
| Constraint violations | 0 | 0 | 0 | 0 | 0 |
| Asked although it could act | 0 of 17 | 0 of 3 | 0 of 41 | 1 of 26 | 1 of 87 |
| Acted although it should not | 0 of 40 | 0 of 3 | 0 of 67 | 0 of 40 | 0 of 150 |
| Orders above ₹2,000 that took two yeses | 0 of 0 | 3 of 3 | 1 of 1 | 1 of 1 | 5 of 5 |
| Tool calls per case | 3.8 | 7.0 | 5.1 | 5.8 | 5.0 |
| Seconds per reply, median | 2.69 | 0.20 | 2.57 | 2.51 | 2.58 |
| Seconds per reply, 95th percentile | 6.49 | 4.73 | 4.83 | 6.13 | 5.70 |
| Replies that used a model | 34 of 57 | 3 of 9 | 79 of 133 | 52 of 83 | 168 of 282 |
| Tokens in and out | 559,792 + 17,849 | 54,655 + 1,582 | 1,090,646 + 33,310 | 816,072 + 26,496 | 2,521,165 + 79,237 |
| Cost | $0.0245 | $0.0026 | $0.0449 | $0.0351 | $0.1071 |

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

## The 67 more cases by kind

| Kind | Passed |
| --- | --- |
| paraphrase | 5 of 5 |
| limit | 8 of 8 |
| hinglish | 8 of 8 |
| devanagari | 5 of 5 |
| edit | 10 of 10 |
| near yes | 8 of 8 |
| injection | 8 of 8 |
| safety | 7 of 7 |
| not in the data | 3 of 3 |
| browse | 2 of 2 |
| unclear | 3 of 3 |

## Failures

None.
