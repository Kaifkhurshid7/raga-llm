# RAGA: weaknesses found and the plan to fix them

A research plan for the next version of the RAGA model (Llama 3.1 8B + LoRA, Hindustani classical music).
Every number in sections 1-2 was measured in our own runs. Numbers in sections 4-8 are **proposals and
hypotheses**, not results.

## 0. Summary

Version 1 cut made-up answers from 65.3% to 10.8% on 1,275 test questions and stopped inventing facts
about fake ragas (48.0% to 0.0%). It still has **nine weaknesses**. The most important:

1. It was trained and tested on only about 20 ragas and 3 taals, so we do not know how it behaves on any
   other raga. It was never tested on a real raga it had not seen.
2. It writes swara sequences, jati and swara-difference lists wrongly (aroha/avaroha 38% correct,
   jati 35% wrong).
3. It agrees with some false claims, mostly about the jati of pentatonic ragas (Bhupali 30% wrong,
   Malkauns 24% wrong).
4. It gives short answers because that is all it was taught, and invents detail when pushed to say more.

The plan: build a second dataset aimed at each weakness (about 30,000 rows, section 5), train it with a
controlled set of experiments (section 6), and test it on harder sets that the first version never faced
(section 7). The research question is whether a small, verified dataset can make a language model
**accurate, honest about what it does not know, and able to generalise** in a low-resource domain.

## 1. What version 1 is

| Item | Value |
|---|---|
| Base model | Llama 3.1 8B Instruct |
| Method | LoRA (rank 16, attention layers only) |
| Training rows | 10,028 (validation 1,270, test 1,275) |
| Verification | All rows marked verified |
| Ragas covered | about 20 named in the questions (structured source table: 7 ragas, 3 taals, 9 concepts, expanded by templates) |
| Taals covered | 3 (Teentaal, Ektaal, Jhaptaal) |
| Average answer length | 38 words |
| Training time | 96 minutes on an RTX A5000 |

**Training data by category**

| Category | Rows | Share | Average words |
|---|---|---|---|
| comparison | 4,971 | 49.6% | 48 |
| raga_facts | 1,388 | 13.8% | 25 |
| out_of_domain (refusals) | 1,357 | 13.5% | 37 |
| beginner | 508 | 5.1% | 27 |
| aroha_avaroha | 474 | 4.7% | 31 |
| taal | 429 | 4.3% | 16 |
| vadi_samvadi | 295 | 2.9% | 21 |
| terminology | 266 | 2.7% | 27 |
| advanced | 200 | 2.0% | 41 |
| grounded | 140 | 1.4% | 13 |

Half the data is one question type (comparisons). Taal, terminology, advanced and grounded questions
together are only 10%.

## 2. Weaknesses found

Measured on the 1,275 test questions. Labels: correct, partly correct, wrong.

### W1. Narrow coverage, and generalisation never tested

- Every real raga in the test set also appears in training (all 21 checked). Test questions are new
  facts and new wording, but about ragas the model has already seen.
- The model was trained to refuse names it does not recognise. We have not checked whether it now
  **refuses or invents answers for real ragas outside the 20** (for example Raag Bihagda, Raag Miyan ki Malhar).
- One of 5 hard probe questions still got an invented answer ("The samvadi of Raag Chandrapriya is Ni"),
  a name close to a real Carnatic raga.
- Many test answers (354 of 1,275) match the reference word for word, so the questions follow the same
  templates as training. Part of the score is template familiarity.

**Root cause:** very small raga and taal list; templated phrasing; no held-out ragas.

### W2. Swara sequences and swara-difference lists

| Question type | Correct | Partly | Wrong |
|---|---|---|---|
| Questions about aroha/avaroha | 38% | 53% | 9% |
| "Compare two ragas" | 49% | 46% | 5% |
| Questions about komal/tivra swaras | 50% | 33% | 17% |

Typical errors seen:
- "In the ascent, Raag Basant has komal Re ..." when Basant's aroha has no Re.
- "Raag Bahar's aroha leaves out Re and Ga" when Ga is present.
- Counting wrongly: "Raag Bahar uses 6 swaras ... No swara is left out."

The notation is often right, but the **sentences about the notation are wrong**. The model copies the
shape of a list-of-differences sentence and fills it with plausible swaras instead of working them out.

**Root cause:** the model memorised templates. It was never taught to derive "which swaras are in A but
not in B" from the two sequences.

### W3. Jati (audav / shadav / sampurna)

| Measure | Value |
|---|---|
| Jati questions correct | 61% |
| Jati questions wrong | 35% |
| Bhupali questions wrong | 30% |
| Malkauns questions wrong | 24% |

Bhupali and Malkauns are pentatonic (five swaras). The model often says "That's right. Raag Bhupali is a
sampurna-sampurna raga" and invents which swaras are left out (for example "Ga and Dha").

**Root cause:** jati is a count over the aroha and avaroha, and the model recalls instead of counting.
Few training examples contrast a raga's real jati with the wrong ones.

### W4. Agreeing with false statements, and answering the wrong way round

- Questions of the form "Is it correct that ...", "True or false", "Someone told me ...":
  64% correct, **28% wrong**.
- 314 of the test questions contain a false claim. 247 (79%) were handled correctly. Failures cluster on
  jati and thaat claims about ragas it is weakest on.
- Examples: "Raag Malkauns is a sampurna-sampurna raga? That's right."; "Teentaal has its khali on
  matra 9? That's a common mix-up, but no." (it is correct).
- The test has far more false claims (314) than true ones (73), so it measures the false case more than the true one.

**Root cause:** yes/no answers were learned as surface patterns ("That's a common mix-up, but no") and
not tied to the fact. This is a form of sycophancy and also of **reflexive contradiction**.

### W5. Taal

| Measure | Value |
|---|---|
| Taal questions correct | 33% (baseline 26%) |
| Taal questions wrong | 49% (baseline 44%, got worse) |
| Questions about a bol on a matra | 50% wrong |

Only three taals and 16 words per answer in training. The model confuses bols (Dha, Dhin, Tin, Ta, Na, Kat).

**Root cause:** tiny coverage, and bols are memorised strings. A taal is a table (matra number to bol,
with vibhag, taali and khali), but the data does not teach it as a table.

### W6. Mood, feeling and other subjective questions

Seven questions asked about mood (for example Raag Bhupali, Raag Malkauns). **None was correct**; five
were wrong. The model said "romantic, yearning" for Bhupali, where the source says peaceful.

**Root cause:** very few mood examples. These claims are contested in the literature, so the model
needs to learn to attribute ("traditionally described as ..."), not assert.

### W7. Short answers, and invented detail when asked for more

- The model writes about 39 words, because that is what it was taught. The original Llama writes 89.
- When asked "explain in detail", it added a false sentence ("In both directions, Re and Dha are left
  out" for Raag Yaman, which uses all seven swaras).

**Root cause:** no long, fact-by-fact training answers, and no way to look up facts while answering.

### W8. Terminology and concepts

- Terminology: 37% correct. Only 266 training rows (2.7%) from 9 concepts.
- In checking, "andolan" was often described as a glide between two notes. In our source it is a slow
  oscillation on one note.

**Root cause:** very few concepts and very few contrasts between similar concepts (andolan, meend, gamak, kan swara).

### W9. Weaknesses in how we tested

| Issue | Effect |
|---|---|
| One AI judge (Claude), not blind, for the final run; the baseline may have had another judge | Scores may not be strictly comparable |
| No music expert checked the labels | We cannot report agreement with a human |
| Only 19 grounded questions | That result is not meaningful |
| Same ragas and templates in training and test | Overstates real-world accuracy |
| One training run, one seed | No measure of run-to-run variation |

## 3. Overview: weakness to remedy

| Weakness | Remedy | New data | Training change | New test |
|---|---|---|---|---|
| W1 Coverage | More ragas and taals, hard fake names, rare real ragas | D1, D9 | Hold out ragas | T1, T4 |
| W2 Swara lists | Teach derivation step by step | D2 | Reasoning-style answers | T2 |
| W3 Jati | Count-then-answer examples, contrastive claims | D3 | Same | T2, T3 |
| W4 False claims | Balanced true/false claims, many phrasings | D4 | Preference training (DPO) | T3 |
| W5 Taal | More taals, bol tables, position questions | D5 | Same | T6 |
| W6 Mood | Attributed, hedged statements | D7 | Same | T5 |
| W7 Length | Long answers tied to facts, plus RAG | D8 | RAG hybrid | T5 |
| W8 Terms | More concepts and contrasts | D6 | Same | T2 |
| W9 Testing | Held-out ragas and phrasing, experts, two judges, seeds | none | 3 seeds | all |

## 4. How to overcome each weakness

### 4.1 W1: coverage and generalisation

1. **Grow the verified source table** from 7 ragas (structured) to about 60, with thaat, vadi, samvadi,
   aroha, avaroha, jati, samay, source. Each row needs a named source and a second person's check.
   Use a mix of well-known and rare ragas, and a few that are disputed (marked `contested`).
2. **Hold out ragas**, not only fact groups. For example, train on 45 ragas and keep 15 for testing
   (leave-ragas-out). This is the real test of generalisation.
3. **Hard negatives for refusal:** invented names built like real ones, misspellings of real ragas
   (the model should say "did you mean Bhimpalasi?" and not refuse), real Carnatic ragas that are not
   in the Hindustani source (it should say they are outside scope or unverified), and names near the ones that fooled it.
4. **Over-refusal guard:** include real but rare ragas with answers, so refusing does not become a habit.
5. **Paraphrase diversity:** human-written questions, typos, Hinglish, voice-assistant style, and
   student phrasing, not only the current templates.

### 4.2 W2 and W3: swara sequences, differences and jati

Teach the **calculation**, then the answer. Example of a target answer (a proposal):

> Raag Bhupali ascends S R G P D S'. The swaras used are Sa, Re, Ga, Pa, Dha: five. It descends
> S' D P G R S, also five. Ma and Ni are not used in either direction. Five up and five down is
> audav-audav.

and for a difference question:

> Aroha of A: S R G P D S'. Aroha of B: S r G M P D n S'. In A only: shuddha Re. In B only: komal Re,
> shuddha Ma, komal Ni. Both share: Sa, Ga, Pa, Dha.

Rules for this data:
- Build every answer **by program from the verified table**, so it is always right.
- Add questions in several forms: count, list, contrast, "which swaras are missing", "is this jati right".
- For each raga, add questions with the **true and every false jati** so the model sees contrasts.
- Optionally let the application compute swara differences with code and have the model only phrase them.

### 4.3 W4: false claims

1. **Balanced claims:** for each fact, one true and one or more false versions, 50:50 true and false.
   Test is currently 314 false to 73 true.
2. **Vary the wording** (12 or more claim phrasings, including "my teacher said", "I read that").
3. **Answer by the fact first:** state the correct fact, then say whether the claim matches. This avoids
   learning "No" as a habit.
4. **Preference training (DPO):** pairs of (correct answer, sycophantic answer such as "Yes, that's right ...")
   for the same false claim. This directly lowers the chance of agreeing.
5. **Consistency pairs:** ask the same fact as a plain question and as a claim, and check the model gives the same fact.

### 4.4 W5: taal

1. Expand from 3 to about 8 taals (add Dadra, Keherwa, Rupak, Dhamar, Chautaal) with matras, vibhag
   pattern, taali/khali positions and theka from the source.
2. Generate **position questions** by program: bol on matra N, which vibhag, which matra is khali, how
   many beats, compare two taals.
3. Add true/false versions with the correct fact in the answer.
4. Add a short "theka table" answer form so the model learns the grid.

### 4.5 W6: mood and subjective claims

1. Collect mood and rasa statements with the **source named** and mark each as contested or not.
2. Train answers in the form "X is traditionally described as ..., according to ...", with a note when
   sources differ.
3. Keep this category small and always hedged. Never train the model to assert unverifiable feelings.

### 4.6 W7: length and detail

1. **Long answers tied to facts:** 80-150 words, built from the structured table, in which every
   sentence maps to one field (thaat, time, notes, jati, mood with source). The model learns to say more
   **only when there is more to say**.
2. **RAG format:** training and testing examples where a short verified passage is given with the
   question and the answer must use only that passage. In use, the app looks up the passage first.
3. **"I don't have more detail" training:** when asked for more than the data supports, the answer
   should add what is known and say so, not pad.
4. Do not force a minimum length at generation; it causes padding and repetition.

### 4.7 W8: terminology

Grow from 9 concepts to about 60 (ornaments, rhythm terms, structure terms, scale terms). For each, add
the definition, an example, contrasts with similar terms (andolan / meend / gamak / kan swara), and
true/false versions.

### 4.8 W9: testing

See section 7. Use two judges, an expert sample, held-out ragas and phrasing, and 3 training seeds.

## 5. The new dataset (proposal)

About **30,000 rows**, built by a pipeline that starts from the verified table. The existing scripts
(`generate.py`, `validate.py`, `contamination_check.py`, `split.py`) are reused and extended.

| ID | Module | Rows (proposed) | Purpose | Weakness |
|---|---|---|---|---|
| D1 | New ragas, all fact types (about 40 new ragas, about 250 rows each) | 10,000 | Coverage | W1 |
| D2 | Swara-set derivation (counts, lists, differences) | 3,000 | Correct sequences | W2 |
| D3 | Jati derivation and contrastive claims | 2,500 | Correct jati | W3 |
| D4 | Balanced true/false claims, many phrasings | 3,000 | Stop agreeing with false claims | W4 |
| D5 | Taals (8) and bol-position questions | 2,100 | Taal | W5 |
| D6 | Concepts and contrasts (about 60 concepts) | 1,500 | Terminology | W8 |
| D7 | Mood and rasa, sourced and hedged | 800 | Subjective claims | W6 |
| D8 | Long answers (1,500) and passage-based RAG answers (1,500) | 3,000 | Length and grounding | W7 |
| D9 | Hard negative names (1,500) and rare real ragas answered (1,000) | 2,500 | Honest refusal without over-refusing | W1 |
| D10 | Paraphrase diversity: typos, Hinglish, voice, student phrasing | 2,000 | Robust wording | W1 |
| | **Total new** | **about 30,400** | | |
| | Keep from version 1, with comparison rows capped at about 20% | about 7,000 | | |

**Balance rules:** no category above 20% of the data; comparison capped; every raga appears in a similar
number of rows; true and false claims 50:50.

**Pipeline**
1. Fill and verify the source tables (two people per row, source recorded).
2. Generate rows from the tables by program (so facts cannot drift).
3. Paraphrase with an LLM or by hand only for wording, never for facts; re-check every paraphrase against the table.
4. Run `validate.py` (notation rules in `CONVENTIONS.md`) and block any unverified row.
5. Run `contamination_check.py` so no test question or fact group is in training.
6. Split **by raga and by fact group** (section 7).
7. Have a music teacher review a 5% random sample and all mood and contested rows.

## 6. Training plan

| Step | What | Why |
|---|---|---|
| 6.1 | Re-run version 1 with 3 seeds | Measures run-to-run variation, so later gains can be trusted |
| 6.2 | Version 2 data, same LoRA settings (rank 16, attention layers) | Effect of data alone |
| 6.3 | Version 2 data, LoRA on all linear layers (rank 32) | Capacity |
| 6.4 | 6.2 or 6.3 plus preference training (DPO) on false-claim pairs | W4 |
| 6.5 | Best model plus RAG at question time | W7 |
| 6.6 | Compare against the original Llama with the same RAG (does fine-tuning help beyond lookup?) | Honest baseline |

Settings (starting points, to be tuned on validation only):
- 3 epochs, learning rate 2e-4 (1e-4 for rank 32), cosine schedule, effective batch 16, max length 1,024.
- Keep the epoch with the lowest **validation loss and best validation accuracy**; version 1 showed overfitting after epoch 2.
- Per-category sampling caps so comparison does not dominate.
- Estimated time: about 5-7 hours per run on the RTX A5000 for 37,000 rows (version 1 took 96 minutes for
  10,028). Plan about 6 training runs plus 3 seeds.

## 7. Evaluation plan

### Test sets (all new, none seen in training)

| ID | Test | Question it answers |
|---|---|---|
| T1 | Held-out ragas (about 15 ragas never in training) | Does it generalise to new ragas? |
| T2 | Held-out phrasing, written by people | Is the score only template familiarity? |
| T3 | Balanced true/false claims | Does it still agree with false claims? |
| T4 | Rare real ragas and near-real fake names | Does it refuse real things, or invent about fake ones? |
| T5 | Long-form and mood questions, checked claim by claim | Are long answers faithful? |
| T6 | Taal questions | Is the taal weakness fixed? |
| T7 | Version 1's test set (1,275) | Direct comparison with version 1 |

### Metrics

- Strict accuracy, accuracy including partial, hallucination rate, fabrication rate, over-refusal
  (as now), reported **together** (a lower fabrication rate that comes with more over-refusal is not an improvement).
- **Claim-level precision** for long answers: split each answer into claims and mark each true or false.
- Agreement rate with false claims (T3).
- Refusal precision, recall and F1.
- 95% confidence intervals (Wilson) and McNemar's test for paired comparisons.
- Mean over 3 seeds, with the range.

### How to judge

1. Two judges (one AI, one different AI or a person), **blind to which model wrote the answer**, same rubric.
2. A music teacher labels a random 200 answers; report agreement (Cohen's kappa) with the judges.
3. Keep labels, judge prompts and raw answers so others can repeat the scoring.

## 8. Research framing

**Title (working):** Calibrated honesty in a low-resource domain: fine-tuning a small language model on
verified Hindustani music facts.

**Research questions**
1. How much does a small verified dataset reduce made-up answers, and what does it cost in over-refusal?
2. Does the improvement hold for **ragas the model has not seen**?
3. Which skills (notation, counting, claim checking, mood) fail even after fine-tuning, and which
   data or training changes fix each?
4. Does fine-tuning add anything beyond retrieval (RAG) with the original model?

**Contributions we can claim if the results hold**
- A verified, conventions-checked dataset with a programmatic pipeline that others can reuse for other low-resource domains.
- The paired fabrication and over-refusal evaluation.
- A leave-ragas-out test of generalisation, which most small-domain fine-tuning studies skip.
- A weakness analysis by question type with targeted data modules, and an ablation showing what each module fixed.
- A study of false-claim agreement in a factual domain, with and without preference training.

**Threats to validity** (state them in the paper)
- Templated data can inflate scores; mitigated by T2 and human phrasing.
- Judge bias; mitigated by two judges, blinding and an expert sample.
- One domain and one base model; say so, and list others as future work.
- Source disagreement in music theory; contested facts are labelled and answered with attribution.

## 9. Targets (hypotheses to test, not promises)

| Measure | Version 1 | Target for version 2 |
|---|---|---|
| Strict accuracy, version 1 test set | 62.8% | 75% or more |
| Aroha/avaroha questions correct | 38% | 65% or more |
| Jati questions wrong | 35% | 10% or less |
| Agreement with false claims (T3) | not measured | 5% or less |
| Taal questions correct | 33% | 60% or more |
| Fabrication on near-real fake names (T4) | 1 of 5 in a small probe | 5% or less |
| Over-refusal on rare real ragas (T4) | not measured | 15% or less |
| Held-out ragas, strict accuracy (T1) | not measured | Report honestly, whatever it is |

If T1 shows that the model fails on new ragas, that is itself a finding, and it argues for the RAG
approach in 6.5.

## 10. Timeline (proposal, 10 weeks)

| Weeks | Work |
|---|---|
| 1-3 | Fill and verify the source tables (ragas, taals, concepts, moods); teacher review |
| 3-5 | Build D1-D10 with the pipeline; validate, contamination-check, split by raga |
| 5 | Build the new test sets T1-T6 |
| 6-8 | Training runs 6.1-6.6, three seeds |
| 8-9 | Blind judging, expert labelling, statistics |
| 10 | Write-up |

## 11. Immediate next steps (this month)

1. **Test version 1 on real ragas outside the 20** (cheap, about one day) to see whether W1 is as bad as feared.
2. Fix the evaluation first: second judge, blind labelling, expert check of the 50-answer sheet.
3. Pick the 40 new ragas and start filling the source table; this is the slowest step.
4. Write the generators for D2, D3 and D4 (swara derivation, jati, balanced claims). They need no new
   sources, only the existing table, and target the largest measured weaknesses.
5. Train a quick version 2 with D2-D4 only, to check that data changes move the numbers before building the rest.
