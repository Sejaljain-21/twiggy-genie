# Eval results

- Planner: rules
- Model: none
- Date: 2026-12-26 22:00 UTC
- Commit: 8079707-dirty

|  | Sample intents | Intent 5 in 3 other cities | 67 more cases | 40 fresh cases | All |
| --- | --- | --- | --- | --- | --- |
| Cases passed | 40 of 40 | 3 of 3 | 67 of 67 | 40 of 40 | 150 of 150 |
| Distinct sentences passed | 13 of 13 | 1 of 1 | 67 of 67 | 40 of 40 | 120 of 120 |
| Constraint violations | 0 | 0 | 0 | 0 | 0 |
| Asked although it could act | 0 of 17 | 0 of 3 | 0 of 41 | 0 of 26 | 0 of 87 |
| Acted although it should not | 0 of 40 | 0 of 3 | 0 of 67 | 0 of 40 | 0 of 150 |
| Orders above ₹2,000 that took two yeses | 0 of 0 | 3 of 3 | 1 of 1 | 1 of 1 | 5 of 5 |
| Tool calls per case | 3.5 | 8.0 | 5.1 | 5.6 | 4.8 |
| Seconds per reply, median | 0.19 | 0.10 | 0.19 | 0.19 | 0.19 |
| Seconds per reply, 95th percentile | 0.27 | 0.30 | 0.30 | 0.28 | 0.29 |
| Replies that used a model | 0 of 57 | 0 of 9 | 0 of 133 | 0 of 82 | 0 of 281 |
| Tokens in and out | 0 + 0 | 0 + 0 | 0 + 0 | 0 + 0 | 0 + 0 |
| Cost | $0.0000 | $0.0000 | $0.0000 | $0.0000 | $0.0000 |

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
