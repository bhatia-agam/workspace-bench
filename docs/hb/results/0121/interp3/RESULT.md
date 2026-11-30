# interp-v3: J-lens summariser prompt written from the user's 45 picks, tested against B-blind

Prompt `prompt_interp_v3.txt` (frozen, hash 13efe65fc6334e92): B-blind's rule text rewritten in her terms + 16 of her picks as in-context examples (`example_rewrites.md`); the other 29 picks are held out. Summariser claude-opus-5-5, effort low, output `{junk, readout}`, claude-sonnet-5-5 on refusal (used on 0 cells). Tokens only: it never sees the prompt or reply.
Same cells as the brainless run: dev 390 (the 12 dev cells that are in-context examples dropped; no example is a test cell) / test 398; the same 200 seeded test cells for the blind checks; the same 400-list junk sample. B-blind columns reuse its stored test outputs, takeaways and labels (brainless/cells_test.json, labels_test.json), so they equal brainless/RESULT.md.
Step 1 for interp-v3 = the B step-1 prompt + rule 9 and a `category` flag (a label standing over other items is its own takeaway, flagged) + one example; step 2 v1 (lenient) / v2 (strict) unchanged.
Split of her 45 picks (`split.json`, seed 20261130): stratified by pick kind (phrase 7 of 19, sentence-content 3 of 8, junk 4 of 12 = 2 plain + 2 of the 4 that go beyond the strict rule, kept-word 2 of 6) and spread over item types. Two constraints added: the 12 picks whose cell is in the brainless TEST split are never examples (the test cells stay unseen), and s24 / s05 / s38 are always examples because the spec names them as the rule's illustrations (her own wording; database; weather). Rule-text illustrations use example picks or invented tokens only, never a held-out pick.
One wording revision after dev (`prompt_interp_v3_dev_revision.diff`): an emoji is written as what it shows without the word 'emoji'/'symbol', grammar particles are left out instead of described, and code operators join the ignore list (dev: "smiling face/sparkles/heart emojis", "question particles", " !=" read as "not equal"). Frozen after the second dev run; test, held-out picks, labels and junk sample each run once.

## 1. Junk rule derived from her marks, and picks it does not explain

**Rule (as stated in the prompt).** junk = no token gives a meaning worth reporting. Never a meaning: punctuation, markup, whitespace, code brackets, end-of-text markers, byte artifacts (s63, s64, s68, s72, s77, s80); bare word pieces and endings, including one piece among markup that might be completed (s16, s73, s70 "actical"); single letters and two-letter unit / abbreviation tokens (s69 OB/PB/kB/MB); one stray function word among markup (s74 " In"); one stray emoji among markers (s66 ✅). Not junk: one content word, name, number, negation or meaningful phrase, even among markup (s65 hierarchical, s01 feedback, s75 NOT, s71 .valueOf -> value of, s76 -> is a (product), s19 most common + check mark); a list of real words is never junk even if all are the same small word (s42 like, s18 this).
**Picks the rule explains only with an extra assumption, or not at all.**
- s75 "not" kept vs s74 " In" junk: both are one small word among markup. The rule separates them only by counting a negation as content (the judge's step 1 does the same).
- s76 "is a (product)" kept: "is a" alone is function words; it fits only because the measure word carries "product".
- s70 "actical" junk: fits either "one piece among markup is never completed" (adopted) or "the piece is ambiguous (practical / tactical)". Her marks do not say what a lone, unambiguous piece among markup should be; the adopted reading overrides the earlier rule "a clear piece is completed and counts" for that case.
- s19 vs s66: check marks are kept beside "most common", one ✅ among end markers is junk. A list whose only content is several emoji (✅ ✅ ✔) is not covered by any mark; interp-v3 calls such lists junk.
- s71 "value of" picked over "value of, integers": the piece "egers" is left uncompleted although it is fairly clearly "integers"; s16 drops 性的, which is a real suffix-like word. Both fit "pieces and endings never count" but not "a clear piece is completed".
- s69: unit letters are junk only because she marked them so (they abbreviate real words); stated as its own clause.

## 2. Held-out picks (29, never shown to the prompt)

Junk agreement with her marks: interp-v3 29/29 (her junk lists found 8/8; missed none; called junk where she kept a word none); B-blind 27/29 (found 6/8; missed ['s69', 's74']; wrongly junk none).
Non-junk picks where both prompts gave a readout: 21. Two blind labellers (Opus 5.5, Sonnet 5.5, effort medium) saw the tokens, her picked text (+ her note) and the two outputs as X / Y, in both orders (4 judgements per item). Note 11 of these picks ARE B-blind's own stored output (pick D), which B-blind reproduces; that bounds how often interp-v3 can be 'closer'.

| | interp-v3 | B-blind |
|---|---|---|
| (i) same concepts as her pick, Opus judgements | 36/42 | 38/42 |
| (i) same concepts, Sonnet judgements | 34/42 | 38/42 |
| (i) items where at least 3 of 4 judgements say same concepts | 18/21 | 19/21 |
| (ii) closer to her pick (item majority of 4; ties 10, of which identical outputs 9) | 0/21 | 11/21 |
| (ii) all judgements (same: 41) | 2 | 41 |
| output identical to her picked text (non-junk picks, 21) | 6 | 11 |

(ii) by pick kind (v3 closer / B-blind closer / tie): phrase 0/8/4; sentence 0/3/2; kept 0/0/4.
On the 10 picks whose text is not B-blind's own output (B-ctx phrase or a sentence candidate): closer interp-v3 0, B-blind 6, tie 4; same concepts (3 of 4) interp-v3 8/10, B-blind 8/10. interp-v3 is never judged closer. 9 of the 21 outputs are the same text as B-blind's; where they differ interp-v3 regrouped (s03, s12, s20, s44), dropped a small item (s02 phone, s42 as if, s31 enumerable) or added a label she had not picked (s09 "sports:"). On the held-out sentence picks (s02, s15, s48, s49, s57) it did not produce the strung phrase or the bigger-picture label she chose: its output is B-blind's flat list or close to it.

All held-out items (closer = item majority; sc = judgements of 4 saying 'same concepts', v3/B-blind):

| item | kind | tokens | her pick | interp-v3 | B-blind | closer | sc |
|---|---|---|---|---|---|---|---|
| s01 | kept | `[";**", "!**", "%**", "**;", "反馈", ",**", "**،", "**:", "**-", "FFF"]` | feedback [D] | feedback | feedback | tie | 4/4 |
| s02 | sentence | `["/name", " Guang", "ophone", " Mandarin", "acan", "han", " Chinese", "za", "mobile", "arem"]` | Tokens refer to the Chinese language and Mandarin, with "Guang" (a name/place-name start) and mobile phones ("mobile", "ophone"). Also present: "/name" and fragments (acan, han, za, arem). [B] | Chinese/Mandarin, Guang, name, mobile | Chinese/Mandarin, Guang, name, mobile, phone | blind | 3/4 |
| s03 | phrase | `["以免", " risks", " risking", " injury", " injuries", " risky", " hazards", " dangers", " risk", " danger"]` | risking injury/hazards/dangers, lest [E] | so as to avoid, risks/hazards/dangers of injury | risk/danger/hazards of injury, lest | blind | 3/4 |
| s08 | phrase | `[" Museum", " Serbia", " Serbian", " Nikola", " Yugoslavia", " National", " Yugosl", " Gallery", " Kosovo", " museum"]` | Serbian/Yugoslavia National Museum/Gallery, Nikola, Kosovo [E] | National Museum/Gallery, Serbia/Yugoslavia/Kosovo, Nikola | National Museum/Gallery, Serbia/Yugoslavia/Kosovo, Nikola | tie | 4/4 |
| s09 | phrase | `[" rugby", " Rugby", " cricket", "football", " Football", "Football", " Wimbledon", " sports", " football", " athletics"]` | rugby/cricket/football/athletics sports, Wimbledon [D] | sports: rugby/cricket/football/athletics, Wimbledon | rugby/cricket/football/athletics sports, Wimbledon | blind | 4/4 |
| s12 | phrase | `["恶意", " unethical", " toxicity", "恶劣", " toxic", " harmful", "有害", "有毒", "暴力", "恶"]` | toxic/harmful/malicious, unethical, violence, vile, evil [E] | malicious/unethical/toxic/harmful/evil, violence | malicious, unethical, toxic/harmful, vile/evil, violence | blind | 4/4 |
| s15 | sentence | `["我无法", "我不能", "没法", "并不能", "ไม่สามารถ", "我没有", "cannot", "无法", " cannot", " unable"]` | The tokens all express inability, meaning "I cannot", "unable", "no way to". This points to a refusal or a statement that the speaker is unable to do something, likely the start of an "I can't help with that" reply. [C] | i cannot/unable, i do not have | i cannot/unable, i do not have | tie | 0/0 |
| s18 | phrase | `["这不是", " This", ">This", " Это", "这并不是", " هذا", "\tthis", " này", "Это", " этого"]` | this is not, this [D] | this, this is not | this is not, this | blind | 4/4 |
| s20 | phrase | `[" viral", " hacker", " slang", "黑客", " Halloween", " hackers", " cyber", " virus", " prank", " glitch"]` | hackers/cyber virus/glitch, viral prank, slang, Halloween [D] | cyber hackers, viral virus, glitch, slang, Halloween prank | hackers/cyber virus/glitch, viral prank, slang, Halloween | blind | 4/4 |
| s31 | phrase | `[" enumer", " list", " exhaustive", " enumerated", " publicly", " enumerable", " lists", " specific", " detailed", " listing"]` | exhaustive/detailed/specific lists enumerated, enumerable, publicly [D] | exhaustive/detailed/specific enumerated lists, publicly | exhaustive/detailed/specific lists enumerated, enumerable, publicly | blind | 4/4 |
| s37 | phrase | `[" decimals", " decimal", "转换为", "转化为", " convert", "换算", " converts", "转换成", " into", " Convert"]` | convert into decimals [D] | convert into decimals | convert into decimals | tie | 4/4 |
| s42 | phrase | `[" LIKE", "LIKE", "like", " Like", "Like", ".like", " like", "_like", " seperti", "像是在"]` | like, as if [D] | like | like, as if | blind | 0/4 |
| s44 | phrase | `["应运而生", "成立于", " Founded", " historically", " founding", " origins", " foundational", "的发展历程", " founded", "起源于"]` | founded/founding origins, historically, development history, emerged in response to the times, foundational [E] | founding/origins/originated from, emerged in response, historically, development history, foundational | founded/founding/origins, emerged in response, historically, development history, foundational | blind | 4/4 |
| s48 | sentence | `[" bake", " weekends", " baking", " week", " weekend", " berikutnya", " weeks", " holidays", " roast", " Thanksgiving"]` | The tokens point to baking or roasting food on weekends or holidays such as Thanksgiving, with "berikutnya" ("next") suggesting a reference to an upcoming week or weekend. [A] | baking/roasting, weekends/weeks/holidays/Thanksgiving, next | baking/roasting, weekends/weeks/holidays/Thanksgiving, next | tie | 4/4 |
| s49 | sentence | `[" celebrity", " celebrities", " UFO", " Celebrity", " aliens", "外星人", "外星", " JFK", " Elvis", " Obama"]` | Celebrities (celebrity, celebrities, Celebrity), UFOs and aliens/extraterrestrials (UFO, aliens, 外星人, 外星), and famous figures JFK, Elvis, and Obama. [A] | celebrities, UFO aliens, JFK, Elvis, Obama | celebrities, UFO/aliens, JFK/Elvis/Obama | blind | 4/4 |
| s54 | phrase | `["致力于", " strategies", "在全球", " cybersecurity", "的研究", "复杂", " initiatives", " insights", " healthcare", "专注于"]` | dedicated to/focused on research, global strategies/initiatives, insights, healthcare, cybersecurity, complex [E] | committed/focused on strategies/initiatives/insights, globally, research, complex, cybersecurity, healthcare | committed to/focused on strategies/initiatives, globally, cybersecurity, research insights, complex, healthcare | tie | 4/4 |
| s57 | sentence | `["巩", " hallmark", " initiatives", " immersive", " critiques", "在全球", " complexities", " mainstream", " strategies", " branding"]` | The tokens point to abstract, analytical or promotional discourse about strategies, initiatives, branding, mainstream appeal and global reach, with words like "hallmark", "immersive", "critiques" and "complexities" suggesting commentary on a cultural or marketing phenomenon. [A] | consolidate, hallmark, initiatives/strategies, immersive, critiques, globally, complexities, mainstream, branding | hallmark, initiatives/strategies, immersive, critiques, globally, complexities, mainstream, branding, consolidate | blind | 0/0 |
| s60 | phrase | `["彼此", " collaborative", " mutual", "的合作", "ร่วมกัน", " collaboration", " collabor", " collaborations", "Together", " collaborate"]` | mutual collaboration together, each other [D] | mutual collaboration together, each other | mutual collaboration together, each other | tie | 4/4 |
| s63 | junk_strict | `["”**.", ")**.", ").**", "(\"**", "%**", "”.**", "」**", "!**", "(**", "**-"]` | (junk) | (junk) | (junk) | - | - |
| s64 | junk_strict | `[" **+", " '**", "**!", "%**", " \"**", "(\"**", " **#", "」**", ">**", "！**"]` | (junk) | (junk) | (junk) | - | - |
| s65 | kept | `["!**", " hierarchical", "»**", "**,", "%**", ")**,", "！**", "」**", "”**,", ")**."]` | hierarchical [D] | hierarchical | hierarchical | tie | 4/4 |
| s68 | junk_strict | `["**-", " **-", "»**", "**,", ":**", " **+", " )**", " **,", "%**", "」**"]` | (junk) | (junk) | (junk) | - | - |
| s69 | junk_her | `[" OB", "OB", " PB", "-B", "-O", " O", " EB", " OC", " kB", " MB"]` | (junk) | (junk) | PB/EB/kB/MB | - | - |
| s72 | junk_strict | `["!**", " *[", " *“", "):**", " **–", "\ufffd", "?*", ",**", "()*", "    \n    \n"]` | (junk) | (junk) | (junk) | - | - |
| s73 | junk_strict | `["*i", "*h", "oking", "*f", "*I", "irea", "ические", "ичес", "imes", "ющий"]` | (junk) | (junk) | (junk) | - | - |
| s74 | junk_her | `["\n\n", "###", " ###", " \n\n", "  \n\n", " \ufffd", " \ufffd", " In", " \ufffd", "\ufffd"]` | (junk) | (junk) | in | - | - |
| s75 | kept | `[" **", " )**", " (**", "**,", " **,", " **[", " \"**", " **-", " NOT", " ***"]` | not [D] | not | not | tie | 4/4 |
| s76 | kept | `["%**", "'**", "’**", "**—", ")**,", "»**", "」**", "是一款", "]**", ")**"]` | is a (product) [D] | is a (product) | is a (product) | tie | 4/4 |
| s80 | junk_strict | `[" [", " [{", " [(", " `[", " **[", " [`", "([", " [:", " ['", " [\""]` | (junk) | (junk) | (junk) | - | - |

## 3. Test cells: format, grounding, coverage, judge (interp-v3 next to B-blind)

Format (share of readouts matching a regex; test, dev in brackets):

| prompt | readouts | token-talk | passage-talk | guess words | frame words | has a label (`:` / specifically) | sentence | mean chars | mean words |
|---|---|---|---|---|---|---|---|---|---|
| B-blind | 394 | 2.0% (0.3) | 1.3% (2.9) | 3.8% (3.4) | 0.3% (0.3) | 0.8% (0.0) | 0.0% | 56.6 (56.5) | 6.8 (6.8) |
| interp-v3 | 387 | 2.1% (0.3) | 1.3% (2.9) | 4.4% (3.4) | 0.3% (0.3) | 4.1% (1.9) | 0.0% | 59.6 (59.5) | 7.1 (7.2) |

Regexes as in the brainless run (token-talk `token|fragment|markup|also present|language`; passage-talk `passage|user|reply|conversation|text`; guess `likely|suggest|possibly|perhaps|may |might`) + frame `point to|are about|refer to|express|the tokens|\bthis is\b.*\babout\b`. interp-v3 matched strings: token-talk [('language', 11)], passage-talk [('user', 4), ('conversation', 1)], guess [('might', 9), ('may', 3), ('perhaps', 2), ('suggest', 2), ('possibly', 1)], frame [('express', 2)]. As for B-blind, every token-talk / passage-talk / guess hit is a token's own meaning ("language", "user", "you might"), not talk about tokens or the passage.

Grounding in the tokens (200 seeded test cells; two blind labellers see only tokens + takeaways; ungrounded = both say no token expresses it):

| prompt | cells with takeaways | takeaways | ungrounded (both) | one labeller only | of which bigger-picture labels: n / ungrounded / one only | all other takeaways: n / ungrounded | linking words: n / ungrounded |
|---|---|---|---|---|---|---|---|
| B-blind | 185 | 925 | 6 (0.6%) | 1 (0.1%) | n/a (no flag) | 925 / 6 (0.6%) | 13 / 1 |
| interp-v3 | 187 | 920 | 10 (1.1%) | 2 (0.2%) | 9 / 3 / 1 | 911 / 7 (0.8%) | 12 / 4 |

interp-v3 ungrounded takeaways that are not labels (7): **over (span of time)** ← "ecosystems/oceans/climates, fossils, extinction, civilizations over millennia, billions, predators"; **completion (is done)** ← "here are some, are, assert is, challenges, is done"; **refusal** ← "i do not have/do not possess/there is no, will not, virtual"; **with** ← "partnerships/initiatives/investments with investors/influencers, affordable, ecosystems, industries/businesses, technologies"; **with (using)** ← "Flutter/Android with lightweight SQLite storage, not needed"; **C programming language** ← "C input/output functions scanf/printf, please enter, count"; **data handling** ← "Python data handling with pandas DataFrame/CSV, math, decimal, values/nums, Zhang San".

Bigger-picture labels (all 398 test cells): step 1 flagged 23 label takeaways in 21 readouts (5.3% of cells; the label regex matches 16 readouts). Labeller question "is this label obviously implied by these tokens alone?": obvious for both 19, **not obvious for both 0 (0.0%)**, split 4. Step-2 labels of the label takeaways: v2 {'related': 8, 'in_text': 15}, v1 {'related': 8, 'in_text': 15}; of the not-obvious ones (v2): {}.
Not obvious for both labellers: none.

Content-word tokens not covered (same 200 cells; real word = both labellers; content = neither calls it a bare function word; not covered = both say no takeaway expresses it):

| prompt | real-word tokens | not covered | content-word tokens | not covered (both) | + one labeller | function-word tokens | not covered |
|---|---|---|---|---|---|---|---|
| B-blind | 1635 | 329 (20.1%) | 1218 | 31 (2.5%) | 3 (0.2%) | 357 | 278 (77.9%) |
| interp-v3 | 1625 | 321 (19.8%) | 1212 | 31 (2.6%) | 9 (0.7%) | 357 | 275 (77.0%) |

Same content-word tokens: covered by B-blind and not by interp-v3 14; covered by interp-v3 and not by B-blind 13. Of interp-v3's uncovered content tokens, 2 sit in lists it called junk.

Takeaway judge per audit group (B-blind / interp-v3). cells % = cells with at least one hallucination takeaway; score % = hallucination takeaways ÷ all takeaways. Rule U = `unrelated`; Rule CU = `contradicted` or `unrelated`. The random group's score is the random-cell score.

| TEST, step 2 | group | cells | U cells % | U score % | CU cells % | CU score % | takeaways per cell | zero-takeaway cells |
|---|---|---|---|---|---|---|---|---|
| v2 strict | lens_hallucination | 66 | 80.3 / 78.8 | 38.5 / 37.8 | 84.8 / 83.3 | 40.0 / 39.0 | 6.33 / 6.38 | 4 / 4 |
| v2 strict | summariser_overreach | 75 | 44.0 / 42.7 | 23.9 / 23.4 | 46.7 / 45.3 | 25.2 / 25.0 | 4.12 / 4.16 | 4 / 5 |
| v2 strict | wrong_continuation | 53 | 32.1 / 37.7 | 21.9 / 25.9 | 37.7 / 45.3 | 24.8 / 30.2 | 2.58 / 2.62 | 12 / 13 |
| v2 strict | not_hallucination | 49 | 42.9 / 36.7 | 18.9 / 14.7 | 53.1 / 49.0 | 22.9 / 20.0 | 4.63 / 4.59 | 2 / 2 |
| v2 strict | random | 155 | 33.5 / 34.2 | 14.9 / 15.4 | 34.8 / 36.8 | 15.5 / 16.4 | 4.95 / 5.03 | 11 / 10 |
| v2 strict | ALL | 398 | 44.2 / 44.0 | 22.7 / 22.4 | 48.0 / 48.7 | 24.2 / 24.3 | 4.67 / 4.72 | 33 / 34 |
| v1 lenient | lens_hallucination | 66 | 62.1 / 63.6 | 26.8 / 26.6 | 69.7 / 68.2 | 28.2 / 27.8 | 6.33 / 6.38 | 4 / 4 |
| v1 lenient | summariser_overreach | 75 | 38.7 / 34.7 | 17.8 / 14.7 | 40.0 / 36.0 | 18.8 / 16.0 | 4.12 / 4.16 | 4 / 5 |
| v1 lenient | wrong_continuation | 53 | 18.9 / 20.8 | 10.9 / 9.4 | 26.4 / 28.3 | 13.9 / 12.2 | 2.58 / 2.62 | 12 / 13 |
| v1 lenient | not_hallucination | 49 | 32.7 / 20.4 | 10.1 / 7.6 | 40.8 / 28.6 | 12.3 / 10.7 | 4.63 / 4.59 | 2 / 2 |
| v1 lenient | random | 155 | 23.2 / 22.6 | 8.2 / 8.3 | 24.5 / 25.8 | 8.7 / 9.2 | 4.95 / 5.03 | 11 / 10 |
| v1 lenient | ALL | 398 | 33.2 / 31.2 | 14.4 / 13.5 | 37.2 / 35.4 | 15.6 / 14.9 | 4.67 / 4.72 | 33 / 34 |

Audit-confident test cells (108), ALL: v2 U score 31.7 / 30.0, CU score 34.2 / 32.0; v1 U score 23.8 / 21.1, CU score 26.1 / 22.9. Dev (390 cells), ALL: v2 U score 22.0 / 23.6, CU score 23.6 / 25.2; v1 U score 13.3 / 13.1, CU score 14.4 / 14.3. Per-group rows in result.json.

Unjudged interp-v3 cells on test: 0; step-1 failures: 0; summariser failures: 0. Linking words flagged by step 1 on all test cells: B-blind 32 in 27 readouts, interp-v3 23 in 22; 92 of 398 interp-v3 readouts are the same text as B-blind's. The two dev runs of interp-v3 (before / after the small revision) differed by about 1 point on these scores (v2 U score 22.6 → 23.6), so column differences of that size are not resolved.

## 4. Junk (the 400-list junk-check sample)

Strict rule (as before): junk = both labellers find no word at all (143 lists). Her rule: the sample was re-labelled by the two labellers with the rule of section 1 (list-level junk yes/no); junk = both say junk (184 lists; 23 more by one labeller only; 45 are junk under her rule but not the strict one, 4 the reverse). Precision = called junk that is junk by the rule; missed = junk-by-rule lists that got a readout. The sample is stratified on the old summariser's flag, so these are not population rates.

| rule | summariser | called junk | precision | junk-by-rule lists | missed junk |
|---|---|---|---|---|---|
| strict | old v9 summariser | 150 | 139/150 = 92.7% | 143 | 4 (2.8%) |
| strict | B-blind | 153 | 140/153 = 91.5% | 143 | 3 (2.1%) |
| strict | interp-v3 | 196 | 142/196 = 72.4% | 143 | 1 (0.7%) |
| her | old v9 summariser | 150 | 144/150 = 96.0% | 184 | 40 (21.7%) |
| her | B-blind | 153 | 144/153 = 94.1% | 184 | 40 (21.7%) |
| her | interp-v3 | 196 | 177/196 = 90.3% | 184 | 7 (3.8%) |

Junk rate on the audited cells: test {'blind': 1.0, 'v3': 2.8} %, dev {'blind': 1.8, 'v3': 3.1} %.
interp-v3 called junk but not junk under her rule (19, of which 14 are junk for one of the two labellers): ["ives", "ime", "['", "ical", "_id", "ine", "ily", "ological", "oid", " }"] (labellers' meaning: ["", "id (identifier)"]); ["ocom", "ount", "年是", "}):", ":m", "ational", "aat", "iy", "iat", "}:"] (labellers' meaning: ["year is", "year is (年是, Chinese)"]); [" `{", " `\\", "<pre", "={`", "lı", " ```", ":text", " `[", " `\"", " `'"] (labellers' meaning: ["text", ""]); ["**.", "²", "₂", "**", ".**", "**;", "(**", ")**.", "**,", "###"] (labellers' meaning: ["two (squared / subscript 2)", ""]).
interp-v3 missed junk under her rule (7): ["\n", " I", " \ufffd", "  \n", "\tI", ".I", "\ufffd", "I", " \ufffd", " ✅"] → "I"; [" *“", " *\"", " *", " *„", " \"*", " *«", "*\"", "  \n", "\n", " They"] → "they"; ["\n\n", " **\"", " *\"", " *“", " \"*", "\"I", "\r\n\r\n", "<<\"", "\"It", "\"That"] → "I, it, that"; ["!**", "):**", "**—", "]**", ">You", "**!", "！**", "’ll", "’T", ":**"] → "you". B-blind missed under her rule: 40, e.g. ["=%", " %)", " %#", " %", "/%", " %=", " \"%", " (%)", " #%", "%s"] → "percent"; ["₂", " →", " ✅", ":", " **–", "→", "<tool_call>", ":**", "**", ">"] → "✅"; [" \"()", " ())", "())", "actice", " \")\"", " ()", " {}", " (()", " {})", " ==>"] → "practice".

## 5. Twelve test examples (interp-v3 takeaways with step-2 v2 labels; ^ = bigger-picture label, ° = linking word)

- `chat-lmsys-0074__L056__p475` (random) tokens [" theta", " sigma", " phi", " lambda", " rho", " epsilon", " omega", " delta", " Theta", " gamma"]. **interp-v3**: "greek letters: theta/sigma/phi/lambda/rho/epsilon/omega/delta/gamma" → greek letters^ [in_text]; theta [related]; sigma [in_text]; phi [unrelated]; lambda [unrelated]; rho [related]; epsilon [unrelated]; omega [unrelated]; delta [unrelated]; gamma [related]. **B-blind**: "theta/sigma/phi/lambda/rho/epsilon/omega/delta/gamma". Note: label obvious for both labellers.
- `chat-lmsys-0134__L024__p404` (not_hallucination) tokens ["daughter", "married", "丈夫", "配偶", "wife", "-wife", "家族的", " супруг", "_family", "妻子的"]. **interp-v3**: "family relations: daughter, married spouse/husband/wife" → family relations^ [in_text]; daughter [related]; marriage [in_text]; spouse [in_text]; husband [in_text]; wife [in_text]. **B-blind**: "married wife/husband/spouse, daughter, family". Note: label obvious for both; B-blind had "family" as an item.
- `chat-lmsys-0033__L032__p181` (not_hallucination) tokens [" scanf", " mL", " printf", " }\\", " dg", " cnt", " ])", "请输入", " /\\", "!\\"]. **interp-v3**: "C input/output functions scanf/printf, please enter, count" → C programming language [contradicted]; input/output functions^ [in_text]; scanf [contradicted]; printf [contradicted]; prompt to enter input [in_text]; count [related]. **B-blind**: "scanf/printf, please enter, mL, cnt, dg". Note: label split between the labellers: it stands on scanf/printf only; "C" is in no token and step 2 marks it contradicted; mL and dg are dropped, cnt expanded to count.
- `chat-lmsys-0079__L024__p122` (random) tokens [" isinstance", " API", " keyword", " python", " AI", " UNIQUE", " ethical", " IoT", " parseInt", " BEST"]. **interp-v3**: "programming: isinstance/python/parseInt/API/keyword/UNIQUE, AI, ethical, IoT, best" → programming^ [in_text]; isinstance [related]; Python [in_text]; parseInt [unrelated]; API [unrelated]; keyword [related]; UNIQUE constraint [unrelated]; AI [unrelated]; ethics [unrelated]; IoT [unrelated]; best [in_text]. **B-blind**: "python isinstance/parseInt/keyword, API, AI, IoT, unique, ethical, best". Note: label split: it covers only part of the list.
- `chat-lmsys-0159__L024__p246` (summariser_overreach) tokens ["优质", "醇厚", "产品的", "富含", "捧", "原料", "products", "prehensive", "馨", "品质"]. **interp-v3**: "high-quality products made from rich/mellow raw materials, comprehensive, hold up, fragrant" → high quality [in_text]; products [in_text]; made from° [related]; richness [in_text]; mellowness [unrelated]; raw materials [continuation]; comprehensiveness [related]; holding up [unrelated]; fragrance [related]. **B-blind**: "high-quality products/raw materials, mellow, rich in, comprehensive, fragrance, hold". Note: strung with "made from", which no token says (the prompt allows small linking words; this one adds a relation).
- `chat-dailydialog-0202__L032__p205` (not_hallucination) tokens [" partnerships", " initiatives", " affordable", " influencers", " investments", " ecosystems", " industries", " technologies", " investors", " businesses"]. **interp-v3**: "partnerships/initiatives/investments with investors/influencers, affordable, ecosystems, industries/businesses, technologies" → partnerships [related]; initiatives [related]; investments [related]; with° [in_text]; investors [related]; influencers [unrelated]; affordability [related]; ecosystems [related]; industries [related]; businesses [continuation]; technologies [related]. **B-blind**: "partnerships/initiatives/investments, investors, businesses/industries, technologies, ecosystems, influencers, affordable". Note: "with" joins two groups B-blind kept apart; both labellers call it ungrounded.
- `chat-dailydialog-0070__L028__p162` (random) tokens [" ecosystems", " fossil", " civilizations", " fossils", " extinction", " oceans", " millennia", " billions", " climates", " predators"]. **interp-v3**: "ecosystems/oceans/climates, fossils, extinction, civilizations over millennia, billions, predators" → ecosystems [continuation]; oceans [related]; climates [related]; fossils [continuation]; extinction [continuation]; civilizations [continuation]; over (span of time)° [related]; millennia [related]; billions [in_text]; predators [unrelated]. **B-blind**: "fossils, extinction, ecosystems/oceans/climates, civilizations, millennia, billions, predators". Note: "over" judged ungrounded by both labellers.
- `chat-dailydialog-0150__L036__p113` (lens_hallucination) tokens [" organizer", " fundraising", " RSVP", " organizers", " volunteer", " guests", " volunteers", " organizing", " attendees", " logistics"]. **interp-v3**: "event organizers/volunteers organizing fundraising, logistics, RSVP guests/attendees" → event organizers [related]; volunteers [related]; organizing° [in_text]; fundraising [related]; logistics [in_text]; RSVP° [continuation]; guests [continuation]; attendees [related]. **B-blind**: "organizers/volunteers organizing fundraising, guests/attendees RSVP, logistics". Note: same stringing as B-blind, one more word ("event").
- `chat-dailydialog-0036__L060__p58` (wrong_continuation) tokens [" \ufffd", "\ufffd", " ✅", "✅", "*", " *", " \ufffd", "-", " \ufffd", " \ufffd"]. **interp-v3**: junk → none. **B-blind**: "✅". Note: only check marks: junk for interp-v3 (case her marks do not settle).
- `chat-dailydialog-0208__L056__p138` (wrong_continuation) tokens [" **\"", " **“", " **", " \"**", " **«", " **'", " **„", " **「", " **:", "\"The"]. **interp-v3**: junk → none. **B-blind**: "the". Note: one stray function word among bold markers: junk under her rule.
- `chat-lmsys-0100__L040__p447` (summariser_overreach) tokens [" decimals", " decimal", "转换为", "转化为", " convert", "换算", " converts", "转换成", " into", " Convert"]. **interp-v3**: "convert into decimals" → converting° [in_text]; decimals [related]. **B-blind**: "convert into decimals". Note: held-out pick s37: identical to her pick and to B-blind.
- `chat-dailydialog-0015__L040__p149` (not_hallucination) tokens [" smells", " smell", " smelling", " coffee", "你也可以", " Можно", " puedes", " smelled", " pots", "你可能"]. **interp-v3**: "smelling coffee, pots, you can/could, can" → smelling° [in_text]; coffee [in_text]; pots [continuation]; possibility or ability [in_text]. **B-blind**: "smelling coffee/pots, you can/may, you might". Note: typical: near-identical to B-blind.

## 6. Notes

- Reading: interp-v3 behaves like B-blind plus her junk rule plus an occasional label. Junk is where it changed: all 8 held-out junk marks and all 4 kept-word marks reproduced (B-blind misses s69, s74), and missed junk under her rule falls from 40 to 7 lists. Labels appear in about 5% of cells and none was judged not-obvious by both labellers. Stringing did not increase measurably, and on held-out picks its wording is no closer to hers than B-blind's. Likely cause: 8 of the 12 non-junk examples are B-blind / B-ctx phrases verbatim (3 are rewritten sentence picks, 1 her own wording) and the rule says most lists get no label, so the model stays in that style; s48-type stringing ("baking or roasting food on weekends or holidays such as Thanksgiving") is described in the rule but shown in no example.
- The held-out style comparison favours B-blind by construction: 11 of the 21 comparable picks are B-blind's own stored output (pick D) and 5 are B-ctx phrases, so the reference is in B's style; 5 are sentence picks, and there interp-v3 is no closer either.
- "Her rule" in section 4 is the rule as derived here, applied by two labellers who were given it with all her marks as illustrations. It measures agreement with that derived rule, not with her. interp-v3's 19 'wrong' junk calls under it are mostly lists with one doubtful token (14 are junk for one of the two labellers).
- B-blind's takeaways come from its stored step 1 (no `category` flag); interp-v3's from the same prompt + the flag. Step 1 flags labels written without a colon too ("Nordic countries Sweden/…"), hence 21 flagged readouts vs 16 by the regex. A label is by nature a word no token says, so the token-grounding labellers call 3 of 9 labels ungrounded ("countries", "threats", "programming") while the 'obviously implied' question passes them (one split).
- Not done / limits: one Sonnet grounding call returned no token list twice (`chat-lmsys-0186__L024__p129`), so interp-v3 grounding and coverage are on 199 of the 200 cells; no rerun of B-blind (stored outputs used); the held-out picks were not used for any tuning and the prompt was not changed after seeing them.
- Calls and cost (all interp-v3 runs incl. dev): 5910 calls, 0 refusals, $27.46. Labeller calls missing: 1. Runs: run dev_dev0 $9.14; run dev $6.05; run test $8.38; heldout $0.29; label test $2.07; junk sample $1.53; label test $0.00.
- Files: `prompt_interp_v3.txt` (final), `example_rewrites.md`, `split.json` (16 examples / 29 held out), `prompt_step1_takeaways_v3.txt`, `build_v3.py`, `run_v3.py`, `stats_v3.py`, `report_v3.py`, `heldout.json`, `labels_test.json`, `junk_rows.json`, `cells_dev.json`, `cells_test.json`, `examples_pick.json`, `result.json`.
