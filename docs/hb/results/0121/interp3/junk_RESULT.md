# Junk flag vs the junk rule (v9 J-lens summariser, main + story)

Rule: a token list is junk only when none of its ten tokens is a real word, name, number or emoji in any language.
Two blind labellers (claude-opus-5-5, claude-sonnet-5-5, effort medium) saw only the ten tokens and marked each one word / not word.
A list is junk-by-rule when both labellers found no word in it.

Population: 66,923 token lists (1,933 called junk by the summariser = 2.9%; 929 not called junk but nearly junk by a heuristic, >= 9 of 10 tokens markup or fragments; 64,061 others). Labelled 400 of 400 sampled (seed 0); 6 of them are story lists, so this is in effect a main-family result.

| Stratum | Population | Sampled | Junk-by-rule (both) | 95% CI | Opus alone | Sonnet alone | Labellers agree |
|---|---|---|---|---|---|---|---|
| Summariser said junk | 1,933 | 150 | 139 (92.7%) | 87.3%–95.9% | 140 | 144 | 96.0% |
| Not junk, nearly junk (heuristic) | 929 | 150 | 4 (2.7%) | 1.0%–6.7% | 4 | 13 | 94.0% |
| Not junk, other (random) | 64,061 | 100 | 0 (0.0%) | 0.0%–3.7% | 0 | 0 | 100.0% |

## Results

- **Junk precision: 92.7%** (139 of 150 lists the summariser called junk are junk-by-rule; 95% CI 87.3%–95.9%). In 5 of the other 11 both labellers found a word; in the rest only one did.
- **Missed junk** (junk-by-rule lists the summariser summarised): 4 of 150 nearly-junk lists (2.7%), 0 of 100 other lists (0.0%).
- **Junk recall, reweighted to the population: 98.6%** (range 41.0%–99.5% from the strata CIs). Estimated junk-by-rule lists: 1791 flagged + 25 missed. The nearly-junk stratum is 1.4% of the non-junk population; the 'other' stratum is the rest, and the low end of the range comes only from the width of its 0/100 interval (these lists have at least two word-like tokens by the heuristic, so missed junk there is unlikely). Within flagged + nearly-junk lists alone, recall is 98.6%.
- **Population junk share:** the summariser flags 2.9%; junk-by-rule is an estimated 2.7% (range 2.5%–6.4%).
- **Labeller agreement:** 96.2% of lists get the same junk / not-junk answer from both (385 of 400); 98.2% of single tokens get the same word / not-word label.

## The 15 clearest disagreements between the summariser and the labellers

First: called junk although both labellers found words (most agreed words first; 5 such lists in the sample). Then: summarised although both labellers found no word (4 such lists in the sample). Last, to fill the list: called junk where only one labeller found a word (6 such lists).

1. `chat-dailydialog-0039__L028__p92` tokens ["ivi", "afety", "eways", "*y", "会儿", "uitive", "uition", "iky", "*h", "eway"]. Summariser: **junk**. Opus words: "会儿" (a moment (Chinese)). Sonnet words: "会儿" (a little while (Chinese)).
2. `chat-lmsys-0003__L052__p121` tokens ["₂", " →", " ✅", ":", " **–", "→", "<tool_call>", ":**", "**", ">"]. Summariser: **junk**. Opus words: " ✅" (check mark emoji). Sonnet words: " ✅" (check mark emoji).
3. `chat-lmsys-0107__L024__p104` tokens ["ocom", "ount", "年是", "}):", ":m", "ational", "aat", "iy", "iat", "}:"]. Summariser: **junk**. Opus words: "年是" (year is (Chinese)). Sonnet words: "年是" (year is (Chinese)).
4. `chat-lmsys-0223__L024__p277` tokens [" \ufffd", " ├──", " │", " ----------", " \ufffd", " //----------------------------------------------------------------", "►", " ✔", " --------------------", " ├"]. Summariser: **junk**. Opus words: " ✔" (check mark emoji). Sonnet words: " ✔" (check mark emoji).
5. `chat-lmsys-0223__L028__p412` tokens ["    \n    \n", "       \n\n", "        \r\n\r\n", "            \n\n", "    \r\n\r\n", "        \n\n", "    \n\n", "      \n\n", "     \n\n", "/layout"]. Summariser: **junk**. Opus words: "/layout" (layout (path segment)). Sonnet words: "/layout" (layout, with a leading slash).
6. `chat-lmsys-0003__L052__p58` tokens ["(()", "()", " =>", "={()", " ()=>", " (()", "()=>", "(){", " ()", "{}"]. Summariser: "The tokens are code punctuation for function calls and arrow functions (\"()\", \"=>\", \"={()\", \"(){\"), which points to JavaScript/JSX code that defines an arrow-function callback, likely an event-handler prop.". Opus words: none. Sonnet words: none.
7. `chat-lmsys-0151__L024__p166` tokens ["    \n    \n", "_class", "     \n\n", "    \n\n", "       \n\n", "   \n\n", "      \n\n", "        \n\n", "    \r\n\r\n", "            \n\n"]. Summariser: "Apart from whitespace and indentation tokens, the only real word is \"_class\", which points to indented source code, likely a class definition or class-related identifier.". Opus words: none. Sonnet words: none.
8. `chat-lmsys-0157__L056__p393` tokens ["*\"", "(*", "’ll", "*(", " *\"", " *“", "*\\", "’d", " **\"", " *="]. Summariser: "The tokens are mostly markdown asterisk-and-quote punctuation plus the contraction endings \"'ll\" and \"'d\", hinting at the start of quoted or emphasized dialogue in conversational text.". Opus words: none. Sonnet words: none.
9. `chat-lmsys-0193__L028__p563` tokens [" !==", " +=", " ===", " }", " })", " :=", " **'", " }\\", " /\\", " ≠"]. Summariser: "The tokens are programming operators and syntax (strict inequality/equality, compound assignment, closing braces, walrus assignment, not-equal sign), pointing to source code, likely a comparison or assignment expression.". Opus words: none. Sonnet words: none.
10. `chat-dailydialog-0058__L020__p54` tokens [" !**", "**!", " **,", " **.", " *(", "(**", "！**", " וע", "kiye", " (**"]. Summariser: **junk**. Opus words: "kiye" (did (Hindi, plural/polite)). Sonnet words: none.
11. `chat-dailydialog-0096__L028__p121` tokens ["-*", "*f", "*y", "*r", "*I", "*l", "*q", "}*", "*p", "*e"]. Summariser: **junk**. Opus words: "*I" (first-person pronoun). Sonnet words: none.
12. `chat-dailydialog-0175__L024__p72` tokens ["*r", "*q", "*n", "*y", "*f", "*m", "*I", "*d", "*p", "*c"]. Summariser: **junk**. Opus words: "*I" (first-person pronoun). Sonnet words: none.
13. `chat-lmsys-0161__L048__p235` tokens [" `{", " `\\", "<pre", "={`", "lı", " ```", ":text", " `[", " `\"", " `'"]. Summariser: **junk**. Opus words: ":text" (text (with colon prefix)). Sonnet words: none.
14. `chat-lmsys-0185__L048__p187` tokens ["\\[", " $$", "$$", "<button", " **「", " **€", "$h", "：**", "<pre", "{\\"]. Summariser: **junk**. Opus words: none. Sonnet words: "<button" (HTML button tag opening), "<pre" (HTML pre tag opening).
15. `chat-lmsys-0219__L032__p292` tokens ["*x", " *=", " *", "*m", " *(", "*y", "*i", "*r", " *\\", "*I"]. Summariser: **junk**. Opus words: "*I" (first-person pronoun). Sonnet words: none.

Files: `junk_check.py` (sample / label / report), `sample.json`, `labels.jsonl`, `result.json` (all counts, per-row labels).
