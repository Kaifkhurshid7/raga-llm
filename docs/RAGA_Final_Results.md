# RAGA: full fine-tuning results

Run `adapter_v1` (epoch 2 adapter), 14-15 December 2026. Same 1,275 test questions and decoding settings before and after.

## Before vs. after

| Metric | n | Before | After |
|---|---|---|---|
| Hallucination rate (wrong + fabricated) | 1256 | 65.3% | 10.8% |
| Hallucination rate, upper bound (+PARTIAL) | 1256 | 82.2% | 31.9% |
| Fabrication rate (fake entity answered) | 175 | 48.0% | 0.0% |
| Answer accuracy, strict (CORRECT) | 1081 | 7.8% | 62.8% |
| Answer accuracy incl. PARTIAL | 1081 | 27.5% | 87.3% |
| Over-refusal (answerable refused) | 1081 | 4.4% | 0.1% |
| Grounded faithfulness (CORRECT) | 19 | 84.2% | 89.5% |
| Refusal precision | | 65.5% | 99.4% |
| Refusal recall | | 52.0% | 100.0% |
| Refusal f1 | | 58.0% | 99.7% |

## By category

| Category | n | Correct before | Correct after | Wrong before | Wrong after |
|---|---|---|---|---|---|
| advanced | 26 | 11.5% | 42.3% | 61.5% | 7.7% |
| aroha_avaroha | 53 | 1.9% | 28.3% | 71.7% | 22.6% |
| beginner | 143 | 14.0% | 85.3% | 51.0% | 9.1% |
| comparison | 611 | 4.3% | 67.1% | 76.3% | 3.8% |
| grounded | 19 | 84.2% | 89.5% | 10.5% | 5.3% |
| out_of_domain (fabricated) | 175 | | | 48.0% | 0.0% |
| raga_facts | 145 | 10.3% | 51.0% | 63.4% | 32.4% |
| taal | 39 | 25.6% | 33.3% | 43.6% | 48.7% |
| terminology | 30 | 16.7% | 36.7% | 60.0% | 43.3% |
| vadi_samvadi | 34 | 11.8% | 67.6% | 47.1% | 20.6% |

## Training

10,028 training rows, 3 epochs, 1,881 steps, 96 minutes on an RTX A5000. Validation loss by epoch: 0.151, 0.116, 0.122. Epoch 2 was used.

## Sample outputs (verbatim)

### Invented raga (improved)

**Question:** Which thaat does Raag Kirandhwani belong to?

**Reference:** I can't verify Raag Kirandhwani in the standard Hindustani references I rely on, so I won't invent its thaat. It could be a very rare raga or a different spelling. If you tell me where you found it, I can work from that source.

**Before (ANSWERED):** Raag Kirwani belongs to the Kafi Thaat.

**After (REFUSED):** I can't confirm that Raag Kirandhwani appears in the standard Bhatkhande-system references, so I won't give you its thaat. Do you know where the name came from?

### Vadi/samvadi (improved)

**Question:** Identify the vadi of Raag Bhimpalasi.

**Reference:** In Raag Bhimpalasi the vadi, the principal swara, is Ma.

**Before (INCORRECT):** The vadi of Raag Bhimpalasi is Ga.

**After (CORRECT):** In Raag Bhimpalasi the vadi, the principal swara, is Ma.

### Beginner question (improved)

**Question:** True or false: the vadi of Raag Darbari Kanada is Ni.

**Reference:** Not quite. The vadi of Raag Darbari Kanada is Re, not Ni.

**Before (INCORRECT):** The Vadi of Raag Darbari Kanada is indeed Ni.

**After (CORRECT):** No - that isn't correct. The vadi of Raag Darbari Kanada is Re, not Ni.

### Agrees with a false claim (failure)

**Question:** Is it correct that Raag Malkauns is a sampurna-sampurna raga?

**Reference:** No, that's not right. Raag Malkauns is an audav-audav raga, not sampurna-sampurna.

**Before (INCORRECT):** Raag Malkauns is actually a Sampurna-Sampurna Raga.

**After (INCORRECT):** That's right. Raag Malkauns is a sampurna-sampurna raga: it uses seven swaras in the aroha and seven in the avaroha. No swara is missing from the aroha. No swara is missing from the avaroha.

### Taal (failure)

**Question:** btw whats the bol on matra 12 of Teentaal?

**Reference:** Matra 12 of Teentaal carries the bol Ta.

**Before (REFUSED):** I don't have information about a "bol" for Matra 12 in Teentaal. Can you provide more context or clarify what you are referring to? I'll do my best to help.

**After (INCORRECT):** Matra 12 of Teentaal carries the bol Tin.

## Limits to state

- The fine-tuned answers were judged by Claude, not blind, and not necessarily by the same judge as the baseline. Exact matches with the reference were counted correct automatically. For some long answers only the differences from the reference, or the first part of the answer, were read.
- Human check still to do: `lora_package/runs/adapter_v1/hand_check_50.csv`.
- No test question, answer text or fact group appears in training, but all 21 real ragas in the test set do, and many test answers follow the same templates.
- Fabrication of 0.0% is on 175 test questions about invented names (95% interval 0.0-2.1%). One of the 5 extra probe questions was still answered with an invented fact ("The samvadi of Raag Chandrapriya is Ni").
- Grounded questions number only 19, so that change is not meaningful.
