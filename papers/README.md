# Papers about PEGs, ranked for Peggy

64 papers about Parsing Expression Grammars and closely related topics, published
from 2007 to 2026, by decreasing value for Peggy.

The ranking is about **how much a paper can improve Peggy as it is now**, not about
its quality or fame. It is a judgement based on the abstracts, conclusions, selected
passages and the state of the code in January 2027, not on a complete reading of each
paper. Rank again when priorities change.

## How to use this file

Each entry is meant to be enough to decide whether the paper is needed:

* **Key points**: the technique and its results, with enough detail to plan work;
* **For Peggy**: what it would change here, which is our opinion and not the paper's;
* **Fetch if**: when the full text is worth reading.

The title links to the PDF, except for the papers below. On 2 January 2027, 61 papers
were downloaded this way and compared with the text used for this file. This prints a
paper as text:

    curl -sSL URL -o paper.pdf && pdftotext paper.pdf -

3 papers of SBLP link to their page instead, as the site only gives the PDF to requests
coming from it. Their entry has the command to use.

3 papers are marked **browser only**: their site refuses automated downloads.
Their entries are more detailed, to work without the full text. Ask the user for the
PDF if it is really needed.

A text copy may also exist in this directory, under the name given at the end of each
entry. These copies are not in git, see [Licences](#licences). Formulas are often
garbled in text: check them in the PDF.

Notation: grammars quoted from papers use `/` for ordered choice, where Waxeye uses `|`.

## Where Peggy stands

Observed by running Peggy at commit `f66a47f`:

| Topic | Observation | Papers |
|---|---|---|
| Precedence | `E <- E '-' E \| N` groups `1-2-3` as `1-(2-3)`, with a warning | 1, 10, 26 |
| Errors | A failure only gives the furthest position, not what was expected | 2, 3, 14, 15 |
| Hidden alternatives | `A <- 'a' \| 'ab'` never matches `ab`, without any warning | 4, 11, 34 |
| Empty repetitions | `*(?'a')` stops at run time, without any warning | 28, 29 |
| Memory | ECMAScript: about 440 bytes per character, 47 without memoization | 5, 12, 13, 15 |
| Speed | About 68 kB/s for ECMAScript, 285 kB/s for JSON | 6, 7, 17 |
| Memoization | 174 of 179 ECMAScript rules are memoized, 1 of 12 for JSON | 5, 13 |
| Left recursion | Direct, indirect, mutual and nullable cases tried all work | 1, 16, 26 |

Speeds are from one machine and small inputs: only compare them with each other.

## Suggested order of work

1. **Report what was expected at the furthest failure** (paper 2). Small and visible.
2. **Warn about hidden alternatives** (paper 4). Start with literals which are a prefix
   of a later one. Warn about repetitions of something empty at the same time
   (paper 28).
3. **Match repeated character classes and regular rules at once** (papers 6 and 7),
   possibly with the `re` module. Measure first.
4. **Precedence levels for left-recursive rules** (papers 1 and 10). Closes a `TODO` item.
5. **Test with generated inputs and grammars** (papers 9, 18
   and 19), and with real grammars translated from ANTLR (paper 11), before the
   deeper changes below.
6. **Release memoized results with cuts** (papers 5 and 15). The same analysis then helps
   with automatic error labels (paper 3).
7. **Labels and tree construction** (papers 8 and 20), to support more of PEG.js.

## 1. Most valuable: directly applicable

### 1. [Left Recursion in Parsing Expression Grammars](https://arxiv.org/pdf/1207.0443)

Sérgio Medeiros, Fabio Mascarenhas, Roberto Ierusalimschy. Science of Computer Programming 96, 2014. 12,000 words, `2014-medeiros-left-recursion.txt`.

**Key points.** Gives left recursion a formal meaning, "bounded left recursion": a table indexed by (rule, position) first holds *fail*, the rule is evaluated again with its previous result as the seed, and this stops when the match no longer grows. Covers direct, indirect and nullable cases, and proves termination for any grammar.

Section 4 adds **precedence levels**. Each recursive call has a level, and the level of the call being grown is stored in the table. A left-recursive use at level `k` fails when `k` is lower than the stored level. `E <- E1 '+' E2 / n` is left-associative, and `E <- E2 '+' E1 / n`, or equal levels, right-associative. A complete example: `E <- E1 '+' E2 / E1 '-' E2 / E2 '*' E3 / E2 '/' E3 / E3 '**' E3 / '-' E4 / '(' E1 ')' / n`. Requiring `k` to be strictly higher makes left associativity the default. The authors suggest generating levels from `%left`/`%right` declarations.

**For Peggy.** This is the "left-recursion operator precedence" item of `TODO`. The engine already grows a best result the same way, and has the documented limitation: `E <- E '-' E | N` parses `1-2-3` as `1-(2-3)`. Levels would replace the warning with a real feature. They must become part of what identifies a memoized or active call.

**Fetch if** implementing precedence levels (Figure 3 has the exact rules, section 4 worked examples), or changing how left recursion is evaluated.

### 2. [Error Reporting in Parsing Expression Grammars](https://arxiv.org/pdf/1405.6646)

André Murbach Maidl et al. Science of Computer Programming 132, 2016. 12,000 words, `2016-maidl-error-reporting.txt`.

**Key points.** **Furthest failure**: keep the furthest position where a terminal failed, and the set of what was expected there. Gives messages close to those of predictive parsers, but sometimes with long lists. Can be done in the engine, or with actions which see the current position. Rats! reports rule names instead of terminals, which shortens the list.

**Labeled failures**: `throw l` produces an error which an ordered choice does not catch, unless the choice lists that label. Ordinary failures still backtrack. This is like exceptions, and can express cuts, `nofail` of parser combinators, and predictive parsing.

**For Peggy.** Peggy only returns `Result.furthest`, a bare position. Collecting what was expected there is a small change for a large gain in usability. Labels are a second, larger step which needs grammar syntax.

**Fetch if** adding labels to the grammar syntax (section 4 has the semantics), or comparing the messages of both approaches (section 5). Not needed for the furthest failure.

### 3. [Automatic Syntax Error Reporting and Recovery in Parsing Expression Grammars](https://arxiv.org/pdf/1905.02145)

Sérgio Queiroz de Medeiros, Gilney de Azevedo Alvez Junior, Fabio Mascarenhas. Science of Computer Programming 187, 2020. 16,000 words, `2020-medeiros-automatic-error-recovery.txt`.

**Key points.** Adds labels to a grammar automatically. Algorithm *Standard* walks each rule with its FOLLOW set. In a sequence, once something before has consumed input, each non-nullable rule call or choice which follows gets a label: failing there is an error. The first alternative of a choice, or the body of a repetition, is only annotated if its FIRST set is disjoint from what may come instead. The recovery expression is `(!FOLLOW eatToken)*`, which skips to a token that can follow.

Results on Titan, C, Pascal and Java: at least 75% of the labels written by hand, and acceptable recovery for at least 70% of the invalid files. Its flaw: rules used in a non-LL(1) choice may get wrong labels, and **the grammar then rejects valid inputs**. Algorithm *Unique* only adds labels after tokens which appear once in the whole grammar. All its labels are correct, with 41% to 76% acceptable recovery.

**For Peggy.** Gives good errors without annotating grammars. `analysis.py` already computes first characters, and what can follow a rule in `retried_rules()`. The paper assumes that lexical and syntactic rules are told apart, which Peggy does not do. Comes after labels (paper 2).

**Fetch if** implementing either algorithm (pseudocode of Standard in section 3, Unique in section 5).

### 4. [BITES Instead of FIRST for Parsing Expression Grammar](http://www.romanredz.se/papers/FI2011.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 109, 2011. 7,000 words, `2011-redziejowski-bites.txt`.

**Key points.** Static check for "language hiding": an alternative succeeds, and prevents a later one from matching what it could. `BITES(e)` is the set of inputs on which `e` may consume something: the literal followed by anything for a terminal, nothing for `!e`, the union for a choice, and for a sequence the first element, plus the next ones restricted to inputs on which the previous ones may match nothing. `NULL(!e)` is the set of inputs which do not start with `e` when `e` is made of terminals, so predicates are handled precisely: `(!"abc")[a-z]*` bites inputs starting with a letter, but not with `abc`.

If the alternatives of a non-nullable choice have pairwise disjoint BITES, nothing is hidden, and an alternative failing after consuming anything means that the whole choice fails (which is also the condition for a cut). `NEXTBITES`, what may come after, covers nullable choices and repetitions. The condition is sufficient, not necessary: an overlap is a suspicion, not an error.

**For Peggy.** Peggy says nothing about `A <- 'a' | 'ab'`, where `ab` can never match. It is the most common mistake in PEGs. A warning would fit next to `ambiguous_rules()`. The simple case (a literal which is a prefix of a later one) needs no theory at all; this paper is for the general one.

**Fetch if** extending the check beyond literal prefixes, especially to nullable choices and repetitions (section 8).

### 5. [Packrat Parsers Can Handle Practical Grammars in Mostly Constant Space](https://kmizu.github.io/papers/paste513-mizushima.pdf)

Kota Mizushima, Atusi Maeda, Yoshinori Yamaguchi. PASTE 2010. 7,000 words, `2010-mizushima-cut-operators.txt`.

**Key points.** A cut `e1 ^ e2 / e3` discards the saved alternative `e3` once `e1` has matched. When no alternative at all is pending at position `n`, every memoized result before `n` can be freed.

Cuts are inserted automatically where the terminals which can start the alternatives are disjoint, as in LL(1). Otherwise a predicate is added: `"if" ... / "while" ...` becomes `!"while" ^ "if" ... / "while" ...`, and `("if" ... )* "}"` becomes `(!"}" ^ "if" ...)* "}"`. The language is unchanged. Memory becomes almost constant for Java and JSON, but not for XML, whose alternatives share a longer prefix.

**For Peggy.** On the ECMAScript grammar, memoization costs Peggy about 440 bytes per character instead of 47 without it, and nothing is released while parsing. The analysis is close to the one in `retried_rules()`. Cuts only help if no enclosing rule keeps an alternative, up to the start rule. Results being grown by left recursion must be kept.

**Fetch if** implementing automatic insertion (section 4 defines the prefix relation between terminals, and the functions), or looking for the measurements (section 6).

### 6. [A Text Pattern-Matching Tool based on Parsing Expression Grammars](https://www.inf.puc-rio.br/~roberto/docs/peg.pdf)

Roberto Ierusalimschy. Software: Practice and Experience 39, 2009. 18,000 words, `2009-ierusalimschy-lpeg.txt`.

**Key points.** Design of LPeg, which compiles patterns to a small machine: `Char`, `Any`, `Charset`, `Choice` (save a state), `Commit` (drop it), `Fail`, `Call`, `Return`, `Jump`. Optimizations:

* `Span set`: a repeated character class is one instruction, which never fails;
* `PartialCommit`: a repetition updates its saved state instead of dropping it and saving again;
* `FailTwice` and `BackCommit` for `!` and `&`;
* a choice between two character sets becomes one set, and so does `!set1 set2`;
* choices are made right-associative, so that the first alternative saves a single state;
* a call in last position becomes a jump;
* no state is saved for a choice when its first character test fails ("head fails").

Captures record positions while matching, and values are only built after success.

**For Peggy.** The best source of engine optimizations. Peggy already has the equivalent of head fails, and of spans since `matchers.py` was added. Recording captures and building nodes at the end would avoid creating nodes which backtracking throws away.

**Fetch if** working on the engine: section 4 is short and describes each instruction. The list above is enough to choose what to try.

### 7. [Efficient Parsing with Parser Combinators](https://scg.unibe.ch/assets/archive/papers/Kurs17a.pdf)

Jan Kurš et al. Science of Computer Programming 161, 2018. 17,000 words, `2018-kurs-efficient-combinators.txt`.

**Key points.** A compiler for PetitParser (Smalltalk) which picks the cheapest strategy for each expression: a *specialization* (a loop or a comparison) for simple patterns, a finite automaton for regular expressions, deterministic LL(1) choice from the next character or token, non-deterministic choice which only rejects alternatives, *recognizers* which return true or false where no tree is needed, and the general algorithm otherwise. It names four costs: composing small parsers, useless intermediate objects, backtracking, and saving context.

2 to 4 times faster for context-free grammars, 10 to 20 times for context-sensitive ones, about 10% slower than a hand-written parser.

**For Peggy.** The same approach as `compile_grammar()`, taken much further. The SKIP and VOID modes are already recognizers. The parts which create no trees and are not recursive, such as tokens, are matched by nested functions (`matchers.py`): parsing jQuery is 1.5 times faster. Handing them over to the `re` module, with atomic groups and possessive repetitions, was measured at 2.1 times but rejected: it depends on a module we do not control, does not tell where it failed, and cannot use our cache.

**Fetch if** deciding which expressions are regular, or how to combine tokens with choices (section 3). The list of strategies above is enough to plan.

### 8. [Fast, Flexible, and Declarative Construction of Abstract Syntax Trees with PEGs](https://arxiv.org/pdf/1507.08610)

Kimio Kuramitsu. Journal of Information Processing 24, 2016. 8,000 words, `2016-kuramitsu-ast-construction.txt`.

**Key points.** Declarative operators to build trees. `{ e }` makes a node from what `e` matches, `#Tag` names it, `@e` appends the node made by `e` as a child, `@[n]e` puts it at position `n`, and `{@ e }` starts a new node whose first child is the node on its left. This *left folding* gives left-associative trees from a repetition: `Sum = Product {@ ('+' #add / '-' #sub) @Product }*`. Flat lists and right-associative pairs need nothing special.

Operations are logged, and undone on backtracking; memoized results store finished nodes. Costs about 25% more time in Nez (Java).

**For Peggy.** Answers "Simplify AST" in `TODO`. Peggy only has the three arrows of Waxeye, cannot name children, and rejects PEG.js labels. Labels could be mapped to these operators without running any code from the grammar. Left folding gives left-associative trees without left recursion.

**Fetch if** implementing the operators with memoization (the transactional machine, sections 4 and 5). Paper 27 has a simpler, more recent version of the syntax.

### 9. [Recognising and Generating Terms using Derivatives of Parsing Expression Grammars](https://arxiv.org/pdf/1801.10490)

Tony Garnock-Jones, Mahdi Eslamimehr, Alessandro Warth. arXiv preprint, 2018. 7,000 words, `2018-garnock-jones-generating-terms.txt`.

**Key points.** Generates sentences from a PEG. The derivative of `e` by a character `a` is an expression for what must follow `a`. To generate: pick `a` among the possible first characters, take the derivative, and start again until the expression can match nothing; if a choice leads nowhere, try another character. The set of first characters may be too large, as wrong picks are simply abandoned. Ordered choice and predicates are handled by keeping the conditions still to be checked inside the expression.

**For Peggy.** Answers "Automatic testing" in `TODO`. Generated inputs could be used to compare the engine with a naive one, to compare results with and without memoization, and to show users what their grammar accepts. Only covers grammars without left recursion. A cheaper start is to generate from the grammar as if it were a CFG, and keep what parses.

**Fetch if** implementing derivatives: section 4 has the definitions for sequences, choices and predicates, which are subtle and not given here.

### 10. [Parsing Expression Grammars Made Practical](https://arxiv.org/pdf/1509.02439)

Nicolas Laurent, Kim Mens. SLE 2015. 5,000 words, `2015-laurent-autumn.txt`.

**Key points.** Autumn, a Java library with left recursion (direct, indirect, hidden), associativity and precedence. An **expression cluster** replaces the chain of rules, one per precedence level, by a single rule listing all operators: `E = expr -> E '+' E @+ @left_recur -> E '-' E -> E '*' E @+ @left_recur -> E '/' E -> [0-9] @+`. `@+` starts a higher precedence level, and right associativity is the default.

Without memoization, a layered right-recursive grammar with `L` levels and `P` operators per level needs on the order of `(P+1)^L` calls to parse a single number. Their Java grammar was parsed 3 times faster with a cluster.

**For Peggy.** An alternative to the precedence levels of paper 1, which also addresses speed. The ECMAScript grammar has a deep chain of such rules, one reason why it needs memoization. Compare both before choosing a syntax.

**Fetch if** implementing clusters, or the algorithm for left recursion behind them (section 3).

## 2. Valuable: supports or follows the work above

### 11. [ANTLR2PEG: A tool to convert ANTLR grammars into PEG grammars](https://sol.sbc.org.br/index.php/sblp/article/view/46194)

José Eduardo Santos, Sérgio Queiroz de Medeiros. SBLP 2026. 9,000 words, `2026-santos-antlr2peg.txt`.

Download with `curl -sSL -e https://sol.sbc.org.br/index.php/sblp/article/view/46194 https://sol.sbc.org.br/index.php/sblp/article/download/46194/45953 -o paper.pdf`.

**Key points.** Translates ANTLR 4 grammars to PEGs (an LPeg parser in Lua). Transformations:

* an alternative which can match nothing goes last;
* an alternative which is a syntactic prefix of another goes after it;
* an alternative which must match a "unique" token (used in a single rule) goes first;
* a choice made only of tokens is sorted by decreasing length (`<=` before `<`);
* `e*` followed by something which `e` can start becomes a new rule `R <- e R / &FOLLOW`, to give back input;
* lazy `e1*? e2` becomes `(!FIRST(e2) e1)* e2`;
* identifiers become `!keywords ident`, with `keywords <- ('if' / 'else' ...) !idRest`.

A choice is reported when two alternatives have overlapping FIRST sets and none of this applies. Of the 262 grammars of grammars-v4, 146 are translated, 73 rejected for left recursion and 40 for unsupported features (actions, lexer modes). 62 of the 146 accept all their examples, 54 accept none. On generated inputs (Grammarinator), 48 of 134 agree with ANTLR. Of 10 grammars studied, 8 were fixed by hand to accept all inputs, guided by the reported conflicts.

**For Peggy.** grammars-v4 is a source of real grammars with test inputs, for correctness and speed. The first four transformations are also checks that Peggy could do: each one is a likely mistake in a PEG. Peggy supports left recursion, so it could cover many of the 73 rejected grammars, with precedence from paper 1.

**Fetch if** writing such a converter. The tool itself is [on Zenodo](https://zenodo.org/records/21729424) (MIT).

### 12. [Packrat Parsing with Elastic Sliding Window](https://www.jstage.jst.go.jp/article/ipsjjip/23/4/23_505/_pdf)

Kimio Kuramitsu. Journal of Information Processing 23, 2015. 6,000 words, `2015-kuramitsu-elastic-window.txt`.

**Key points.** Keeps memoized results in one array of `W * N` entries (`W` window size, `N` rules), indexed by a hash of (position, rule) modulo its size. A newer entry simply replaces an older one. Backtracking is very local: a window of 16 bytes avoids repeated work for 99.9% of it. In addition, a rule stops being memoized if none of its first 32 results is ever reused.

**For Peggy.** Bounds memory without any grammar analysis, but loses the guarantee of linear time. Simpler than cuts, and the two ideas are independent: deactivating useless rules fits Peggy as it is. Results being grown by left recursion must not be evicted.

**Fetch if** you need the measurements, or the lookup algorithm (Figure 7). The description above is otherwise enough to implement it.

### 13. [DCGs + Memoing = Packrat Parsing but Is It Worth It?](https://www.mercurylang.org/documentation/papers/packrat.pdf)

Ralph Becket, Zoltan Somogyi. PADL 2008. 6,000 words, `2008-becket-selective-memoing.txt`.

**Key points.** Measures that memoizing every rule is almost always slower than memoizing none, and that one or two well-chosen rules are usually enough. Advice: start with none, and add a rule only if a profile shows a real gain, from the time to parse it, the time to look it up, and how often it is reused. Exponential cases are possible, but not seen in practice.

**For Peggy.** Peggy memoizes 174 of the 179 ECMAScript rules. Doing so is useful there (half as many steps), but probably not for all of them. Suggests choosing them from measurements, for instance with a profiling mode which reports reuse per rule.

**Fetch if** you want the figures for Java. The conclusion above is what matters.

### 14. [Syntax Error Recovery in Parsing Expression Grammars](https://arxiv.org/pdf/1806.11150)

Sérgio Medeiros, Fabio Mascarenhas. SAC 2018. 8,000 words, `2018-medeiros-error-recovery.txt`.

**Key points.** Attaches a recovery expression to each label of paper 2. On an error, the label and position are logged, the recovery expression runs from there (typically skipping to a synchronization point), and parsing goes on. Inside a predicate there is no recovery, and the furthest failure is ignored. With labels written by hand for Lua, trees were at least good for 91% of 180 invalid programs, and excellent for 56%.

**For Peggy.** Needed for editors or to report several errors at once. Comes after labels. One detail applies to paper 2 too: failures inside `!` and `&` should not count in the furthest failure.

**Fetch if** implementing recovery: Figure 4 is the complete semantics, with labels, recovery and furthest failure together.

### 15. [Cut Points in PEG](http://www.romanredz.se/papers/FI2015.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 143, 2016. 4,000 words, `2016-redziejowski-cut-points.txt`.

**Key points.** Finds the points in `A = e0 e1 / e2` after which the alternative is pointless: after `e0` if no input can start with `e0` and also match `e2` followed by what comes after `A`. Undecidable in general, so languages are approximated by the expressions which can start them, which goes beyond LL(1). Each point separates a failure which just means "try the next one" from a real syntax error.

**For Peggy.** Serves both memory (cuts, paper 5) and errors (labels, paper 2). Only defined for grammars without predicates.

**Fetch if** the LL(1) condition of paper 5 finds too few cuts on our grammars.

### 16. [Packrat Parsers Can Support Left Recursion](https://web.cs.ucla.edu/~todd/research/pepm08.pdf)

Alessandro Warth, James R. Douglass, Todd Millstein. PEPM 2008. 7,000 words, `2008-warth-left-recursion.txt`.

**Key points.** The classic algorithm. A rule called again at the same position first fails, which gives a *seed*; the rule is then evaluated again from its memoized result until it stops growing. For indirect recursion, a *head* records which rules are involved, and only those are evaluated again. May take more than linear time.

**For Peggy.** Background for the current engine. Its known defects are described in papers 1 and 26. Peggy parses the failing grammar quoted by paper 1 correctly.

**Fetch if** comparing our algorithm with the original one. Otherwise read paper 1.

### 17. [A Parsing Machine for PEGs](http://www.inf.puc-rio.br/~roberto/docs/ry08-4.pdf)

Sérgio Medeiros, Roberto Ierusalimschy. DLS 2008. 9,000 words, `2008-medeiros-parsing-machine.txt`.

**Key points.** The machine used by LPeg, with formal semantics, the translation from PEGs and a proof of correctness. Programs are built at run time by combining smaller ones.

**For Peggy.** A model for flattening the tree of nodes into instructions, or for generating code again.

**Fetch if** you need exact semantics. For practical work, paper 6 describes the same machine with its optimizations.

### 18. [A Verified Packrat Parser Interpreter for Parsing Expression Grammars](https://arxiv.org/pdf/2001.04457)

Clement Blaudeau, Natarajan Shankar. CPP 2020. 13,000 words, `2020-blaudeau-verified-packrat.txt`.

**Key points.** A naive interpreter and a packrat parser, proven equivalent in PVS. Grammars are analysed first: each expression may fail, succeed without consuming, or succeed by consuming, and termination follows from these three properties. The parse tree records the trace of the parser, and is checked as evidence that the result is right.

**For Peggy.** Suggests a test strategy: a naive interpreter of a few dozen lines as the reference, and a checker which verifies that a tree really derives from the grammar. No left recursion.

**Fetch if** you want the precise rules for the three properties. The proofs themselves are of no use to Peggy.

### 19. [A Type-Directed Algorithm to Generate Random Well-Formed Parsing Expression Grammars](https://doi.org/10.1145/3561320.3561326)

Elton M. Cardoso et al. SBLP 2022. **Browser only.** 7,000 words, `2022-cardoso-random-grammars.txt`.

**Key points.** Generates random PEGs which always terminate. First give each of the `n` rules a random flag, *nullable* or not. Then write the rules one by one with `gen(nullable, forbidden, fuel)`, where `forbidden` lists the rules which cannot come first:

* to be nullable: the empty string, `e*` or `!e`, a sequence of two nullable expressions, or a choice with a nullable alternative;
* not to be nullable: a character, a sequence with at least one non-nullable element, or a choice of two;
* a rule may be called if its flag fits and it is not forbidden;
* the second element of a sequence has no forbidden rule if the first is not nullable;
* `e*` always asks for a non-nullable `e`; `fuel` decreases at each step.

After each rule, the rules which can come first are propagated to the others, so that no left recursion can appear. Tested on 100,000 grammars against the definition of Ford. A [Racket package](https://docs.racket-lang.org/peg-gen/index.html) exists.

**For Peggy.** Random grammars to compare the engine with and without memoization, or with a naive one. The rules above are short to write in Python. Complements paper 9, which generates inputs. Excludes left recursion, so those cases need another source: lifting the "forbidden" restriction gives them, compared with and without memoization.

**Fetch if** the description above is not enough. It should be.

### 20. [Modular Semantic Actions](https://ohmjs.org/pubs/dls2016/modular-semantic-actions.pdf)

Alessandro Warth, Patrick Dubroy, Tony Garnock-Jones. DLS 2016. 9,000 words, `2016-warth-modular-semantic-actions.txt`.

**Key points.** Ohm: semantic actions are kept entirely out of the grammar. An *operation* is a set of functions named after rules, and the number of parameters must match the number of values the rule produces, which is checked when it is defined. Several operations can work on the same tree, and both grammars and operations can be extended by inheritance.

**For Peggy.** A good model for processing trees from Python, without supporting code blocks in grammars: a class with one method per rule, checked against the grammar.

**Fetch if** designing such an interface, or grammar inheritance.

### 21. [The Squirrel Parser: A Linear-Time PEG Packrat Parser Capable of Left Recursion and Optimal Error Recovery](https://arxiv.org/pdf/2601.05012)

Luke A. D. Hutchison. arXiv preprint, 2026. 8,000 words, `2026-hutchison-squirrel-parser.txt`.

**Key points.** Packrat parser claiming all forms of left recursion and optimal error recovery, without annotations and in linear time. Each memo entry has a flag telling whether it is on the current call path, another telling that left recursion was found, and a version. Each position has a version counter: growing a result increments it, which invalidates every older entry at that position. Only rules are memoized, not each expression. Recovery is a second phase, run only if the input was not entirely matched, which skips input at the points marked as incomplete. Implementations in Dart, TypeScript, Java and Python are [on GitHub](https://github.com/lukehutch/squirrelparser).

**For Peggy.** Very relevant, and recent. Versions are a simple way to invalidate results while growing. It is a preprint which had not been peer-reviewed in this version: check its claims on our tests before relying on them.

**Fetch if** changing the left recursion algorithm, or considering recovery without labels. It is short, and Figure 1 is the whole parser.

### 22. [From EBNF to PEG](http://www.romanredz.se/papers/FI2013.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 128, 2013. 8,000 words, `2013-redziejowski-ebnf-to-peg.txt`.

**Key points.** Conditions under which an EBNF grammar can be used unchanged as a PEG. Goes beyond LL(1): alternatives may be told apart by the first *rule* they call instead of the first character, "LL(1p)". Checking it requires comparing the languages of these rules, which cannot always be automated.

**For Peggy.** Could tell users whether a grammar copied from a specification is safe. Same question as paper 4, seen from the original grammar.

**Fetch if** working on grammar conversion. Read paper 4 first for a warning.

### 23. [On the Relation between Context-Free Grammars and Parsing Expression Grammars](https://arxiv.org/pdf/1304.3177)

Fabio Mascarenhas, Sérgio Medeiros, Roberto Ierusalimschy. Science of Computer Programming 89, 2014. 14,000 words, `2014-mascarenhas-cfg-peg-relation.txt`.

**Key points.** Defines CFGs and PEGs in the same style, so that they only differ by their choice operator. An LL(1) grammar defines the same language both ways (with nullable alternatives last). Gives translations to PEGs for strong LL(k), right-linear and LL-regular grammars, which add predicates to choices and keep the structure of the grammar.

**For Peggy.** The theory needed to import grammars from other formats. Paper 11 applies it in practice.

**Fetch if** you need to prove that a conversion is right, or to support LL(k) with k above 1.

### 24. [Incremental Packrat Parsing](https://ohmjs.org/pubs/sle2017/incremental-packrat-parsing.pdf)

Patrick Dubroy, Alessandro Warth. SLE 2017. 8,000 words, `2017-dubroy-incremental-packrat.txt`.

**Key points.** Parses again after an edit by reusing the memo table. Each entry also stores the furthest position *examined*, not just consumed; an edit removes the entries whose examined range it touches, and shifts the others. Positions in entries are relative, so that shifting is cheap. 100 times faster for edits, for about 12% more memory.

**For Peggy.** A small change to a packrat parser, useful only if Peggy targets editors. Needs results which selective memoization does not keep. The maximum examined position is close to `Result.furthest`, but per rule.

**Fetch if** implementing it: the appendix has the complete JavaScript source of both parsers.

### 25. [Fast Incremental PEG Parsing](https://zyedidia.github.io/preprints/gpeg_sle21.pdf)

Zachary Yedidia, Stephen Chong. SLE 2021. 10,000 words, `2021-yedidia-incremental-gpeg.txt`.

**Key points.** Makes paper 24 logarithmic for typical edits. Memoized results are stored in an interval tree with lazy shifts, and repetitions are memoized as trees instead of long lists. Less than 5 ms after an edit, for files up to hundreds of megabytes. Implemented as GPeg, a parsing machine in Go similar to LPeg.

**For Peggy.** The next step after the previous one, and a complete modern parsing machine to compare with.

**Fetch if** incremental parsing with paper 24 proves too slow on large files.

### 26. [Direct Left-Recursive Parsing Expression Grammars](https://tratt.net/laurie/research/pubs/papers/tratt__direct_left_recursive_parsing_expression_grammars.pdf)

Laurence Tratt. Technical report EIS-10-01, Middlesex University, 2010. 7,000 words, `2010-tratt-direct-left-recursion.txt`.

**Key points.** Shows that the algorithm of paper 16 groups operators wrongly when a rule is recursive on both sides: `E <- E '-' E / N` gives `1-(2-3)`. Fixes it for rules which are *definitely* right-recursive, by not growing the right call. Rejects rules which only *may* be, such as `E <- E '-' E ('-' E)? / N`, as the right answer is only known too late.

**For Peggy.** Peggy has the same behaviour and warns about it. The distinction between definite and potential right recursion is useful to refine `ambiguous_rules()`, and the examples are good test cases.

**Fetch if** making left associativity the default for such rules (Algorithm 2), instead of the levels of paper 1.

### 27. [CPEG: A Typed Tree Construction from Parsing Expression Grammars with Regex-Like Captures](https://arxiv.org/pdf/1812.07429)

Daisuke Yamaguchi, Kimio Kuramitsu. SAC 2019. 7,000 words, `2019-yamaguchi-cpeg.txt`.

**Key points.** Infers the type of the trees which a grammar produces. `{ e #L }` makes a tree labelled `L`, `^{ e #L }` folds the tree on its left into a new one. The types are regular expressions over trees, as in XML schemas: `ProdM = Mul[Val, Val*]`. The inference is proven sound. No implementation nor measurements.

**For Peggy.** Could generate typed Python classes, or document the shape of trees. Needs labels first (paper 8).

**Fetch if** implementing type inference for trees.

### 28. [Type-based Termination Analysis for Parsing Expression Grammars](https://doi.org/10.1145/3555776.3577620)

Elton M. Cardoso et al. SAC 2023. **Browser only.** 9,000 words, `2023-cardoso-termination-types.txt`.

**Key points.** Gives each expression a type made of a flag `null` (may succeed without consuming) and a set `head` (rules which may be called first):

* empty: true, {}; character: false, {};
* `e1 e2`: `null1 and null2`, and `head1`, plus `head2` if `null1`;
* `e1 / e2`: `null1 or null2`, and `head1 | head2`;
* `!e`: true, `head`;
* `e*`: true, `head`, and **an error if `e` is nullable**;
* rule `A`: its own type, with `A` added to `head`, and **an error if `A` is already in its `head`** (left recursion).

Types of the rules are found by sending these constraints to the Z3 solver. Proven sound and complete for this type system. Rejects `a (!b / c)*`, where the repetition may not advance. A Racket library, [typed-peg](https://github.com/lives-group/typed-peg), implements it.

**For Peggy.** Peggy stops empty repetitions at run time, but does not warn about `*(?'a')`. `nullable_rules()` already gives what such a warning needs: a loop until nothing changes replaces the solver. The part which rejects left recursion does not apply.

**Fetch if** the rules above are not enough. They should be.

### 29. [TRX: A Formally Verified Parser Interpreter](https://arxiv.org/pdf/1105.2576)

Adam Koprowski, Henri Binsztok. Logical Methods in Computer Science 7(2:18), 2011. 13,000 words, `2011-koprowski-trx.txt`.

**Key points.** PEG interpreter proven correct in Coq, including semantic actions. Grammars are first checked to be well-formed with the definition of Ford, by repeating simple rules until nothing changes, which guarantees termination. The extracted parser handles a complete Java grammar with reasonable speed.

**For Peggy.** Same use as paper 28, with a simpler check and no solver.

**Fetch if** you want the check written as an algorithm.

## 3. Useful for specific features

### 30. [Taming Context-Sensitive Languages with Principled Stateful Parsing](https://arxiv.org/pdf/1609.05365)

Nicolas Laurent, Kim Mens. SLE 2016. 11,000 words, `2016-laurent-stateful-parsing.txt`.

**Key points.** Lets parsers recall what was matched before (indentation, declared names) through a mutable state. The rule: a parser either succeeds, or fails and leaves the state untouched. The state offers four operations: take a snapshot, restore it, compute the difference from a snapshot, and apply a difference. Memoized results store the difference, and left recursion uses the same operations.

**For Peggy.** The cleanest basis if context-sensitive syntax is ever needed: the engine has few places where it backtracks or memoizes.

**Fetch if** adding any kind of parse state.

### 31. [A Declarative Extension of Parsing Expression Grammars for Recognizing Most Programming Languages](https://arxiv.org/pdf/1511.08414)

Tetsuro Matsumura, Kimio Kuramitsu. Journal of Information Processing 24, 2016. 7,000 words, `2016-matsumura-declarative-extension.txt`.

**Key points.** Symbol tables in grammars, without host code: `<def T e>` stores what `e` matched in table `T`, `<match T>` matches the latest symbol, `<is T>` and `<isa T>` test for the latest or any symbol, `<exists T>` tests the table, `<block T e>` and `<local T e>` open nested or isolated scopes. For instance `'<' <def TAG NAME> '>' ... '</' <is TAG> '>'`. Flags also switch parts of a grammar on or off. Tried on C, C#, Java, JavaScript, Lua, Python and Ruby.

**For Peggy.** Shows which few operators cover C typedefs, indentation, closing tags and here documents. The flags could help with the parameters of ECMAScript rules (`[Yield]`, `[In]`).

**Fetch if** writing the semantics of such operators, or looking for how a given language was handled (case studies).

### 32. [Pest control: A formal model of the Pest parser generator](https://sol.sbc.org.br/index.php/sblp/article/view/36942)

Guilherme Daher et al. SBLP 2025. 8,000 words, `2025-daher-pest-control.txt`.

Download with `curl -sSL -e https://sol.sbc.org.br/index.php/sblp/article/view/36942 https://sol.sbc.org.br/index.php/sblp/article/download/36942/36727 -o paper.pdf`.

**Key points.** Formal model of Pest, the Rust parser generator. `push(e)` matches `e` and pushes the text on a stack, `peek` matches the top again, `pop` matches and removes it, `drop` removes it, `peekall` matches the whole stack, `dropall` empties it. Repetitions can be counted: `e^i` and `e[i,j]`. The authors add `top.tonat` and `top.length`, which are not in Pest: `push(number+) ~ ':' ~ char^top.tonat ~ ','` parses netstrings, whose length comes first.

Termination is checked with the types of paper 28, extended to these operators: matching the stack may consume nothing, so it counts as nullable. Semantics in Agda, prototype in Racket. Performance and memoization are not discussed.

**For Peggy.** A small stack could handle indentation or length-prefixed data without host code. Memoized results would then depend on the stack: see paper 30. Counted repetitions are useful alone, and need no stack.

**Fetch if** you need the exact semantics in corner cases, such as an empty stack.

### 33. [A Semantic Framework for PEGs](https://arxiv.org/pdf/2011.04360)

Sérgio Queiroz de Medeiros, Carlos Olarte. SLE 2020. 15,000 words, `2020-medeiros-semantic-framework.txt`.

**Key points.** Executable semantics of PEGs in rewriting logic (Maude). Cuts are generalized: a *local* cut prevents the next alternative of the current choice, a *global* one makes the whole parse fail. Can also generate all strings up to a given length from a grammar.

**For Peggy.** Precise definition of cuts, if they become part of the grammar syntax.

**Fetch if** writing that definition (section 4).

### 34. [Trying to Understand PEG](http://www.romanredz.se/papers/FI2017.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 157, 2018. 5,000 words, `2018-redziejowski-trying-to-understand.txt`.

**Key points.** Calls backtracking *efficient* when trying further alternatives would never change the result: the PEG then means what its EBNF says. No algorithm can decide it in general. Proposes an interactive tool which settles easy cases, and shows the others to the user with the relevant expressions expanded.

**For Peggy.** Shows the limits of automatic checks: some cases need a human. Warnings should explain which inputs are concerned, and be easy to silence.

**Fetch if** the warning of paper 4 reports too many harmless cases.

### 35. [More about Left Recursion in PEG](http://www.romanredz.se/papers/CSP2018.pdf)

Roman R. Redziejowski. CS&P 2018. 5,000 words, `2018-redziejowski-more-left-recursion.txt`.

**Key points.** Conditions under which a left-recursive PEG matches its BNF. Mainly: seeds (the non-recursive alternatives) cannot match nothing, alternatives do not hide each other, and what makes the result grow cannot also follow it. Without predicates.

**For Peggy.** Could refine `ambiguous_rules()`. The last condition explains the trouble with `E <- E '-' E | N`.

**Fetch if** changing when `AmbiguityWarning` is raised.

### 36. [More About Converting BNF to PEG](http://www.romanredz.se/papers/FI2014.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 133, 2014. 7,000 words, `2014-redziejowski-bnf-to-peg.txt`.

**Key points.** Extends paper 22: the languages to compare are approximated by sets of expressions which can start them, expanded step by step until they are seen to be disjoint.

**For Peggy.** Same use. The expansion is a practical way to go beyond first characters.

**Fetch if** paper 22 is useful and not enough.

### 37. [Nez: Practical Open Grammar Language](https://arxiv.org/pdf/1511.08307)

Kimio Kuramitsu. Onward! 2016. 11,000 words, `2016-kuramitsu-nez.txt`.

**Key points.** Grammar language without any host code, shared by implementations in Java, C and JavaScript. Combines tree operators (paper 8), symbol tables and flags (paper 31), and compiles to a small portable machine.

**For Peggy.** Close to the idea of a JSON description of grammars. Shows a complete design where these features fit together.

**Fetch if** designing a new version of the JSON format. Otherwise prefer the two papers above.

### 38. [Stream Processing using Grammars and Regular Expressions](https://arxiv.org/pdf/1704.08820)

Ulrik Terp Rasmussen. PhD thesis, University of Copenhagen, 2017. 65,000 words, `2017-rasmussen-stream-processing.txt`.

**Key points.** Thesis of 65,000 words on streaming parsers, mostly for regular expressions. Only paper D is about PEGs, "PEG Parsing in Less Space Using Progressive Tabling and Dynamic Analysis" (PEPM 2017): the memo table is filled as input arrives, and the rows which can no longer matter are freed. Linear time. In the prototype, many computed entries are never used.

**For Peggy.** Input would not have to be entirely in memory. Another way than cuts to free results, decided while parsing.

**Fetch if** considering streaming input. Read paper D only, near the end.

### 39. [Fast Packrat Parsing in a Live Programming Environment: Improving Left-Recursion in Parsing Expression Grammars](https://hpi.de/oldsite/fileadmin/user_upload/hpi/dokumente/publikationen/technische_berichte/tbhpi135.pdf)

Friedrich Schöne, Patrick Rein, Robert Hirschfeld. HPI technical report 135, 2022. 21,000 words, `2022-schone-live-packrat.txt`.

**Key points.** Report on a packrat parser generator with left recursion (paper 16) in Squeak, a dynamic language. Among the lessons: group characters with a lookup table instead of trying each one, and choose the memo structure by measuring. There, an array of dictionaries was the fastest, indexed by position, then by rule.

**For Peggy.** Practical notes on optimizing in a dynamic language, like Python. Try the same layouts for the memo table.

**Fetch if** optimizing the memo table or left recursion. 21,000 words, so go to the chapters on optimization and evaluation.

### 40. [Pika Parsing: Reformulating Packrat Parsing as a Dynamic Programming Algorithm Solves the Left Recursion and Error Recovery Problems](https://arxiv.org/pdf/2005.06444)

Luke A. D. Hutchison. arXiv preprint, 2020. 18,000 words, `2020-hutchison-pika-parsing.txt`.

**Key points.** Parses from the end of the input to the beginning, and from characters up to rules, by filling a table. Left recursion needs no special case, and everything valid after an error is already parsed. Linear time, but with a large cost per character for large grammars, as every rule is tried everywhere.

**For Peggy.** Another architecture altogether. The author's later work is paper 21.

**Fetch if** never for Peggy as it is. Section on precedence climbing may help with paper 1.

### 41. [Linear Parsing Expression Grammars](https://arxiv.org/pdf/1707.01814)

Nariyoshi Chida, Kimio Kuramitsu. LATA 2017. 7,000 words, `2017-chida-linear-pegs.txt`.

**Key points.** Defines linear PEGs, where a rule may only be called at the end of a sequence, and proves that they are equivalent to finite automata. Ordered choice, predicates and greedy repetitions are all allowed. Whether any PEG is regular is undecidable, but this form can be recognized from its syntax.

**For Peggy.** Tells which rules can safely become automata, or `re` patterns. Complements paper 7. Going through `re` is simpler than building automata.

**Fetch if** converting recursive rules. Non-recursive ones do not need it.

### 42. [Applying Classical Concepts to Parsing Expression Grammar](http://www.romanredz.se/papers/FI2009.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 93, 2009. 5,000 words, `2009-redziejowski-classical-concepts.txt`.

**Key points.** FIRST and FOLLOW for PEGs: sets of terminals instead of characters. Gives LL(1)-like conditions for choices and repetitions, which imply that nothing is hidden or parsed twice. `!` triggers many false warnings.

**For Peggy.** Improved by paper 4, but easier to read first.

**Fetch if** paper 4 is hard to follow.

### 43. [Some Aspects of Parsing Expression Grammar](http://www.romanredz.se/papers/FI2008.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 85, 2008. 6,000 words, `2008-redziejowski-some-aspects.txt`.

**Key points.** First part: approximates the language which a PEG really defines, which soon becomes difficult. Second part: measures backtracking in a parser for C.

**For Peggy.** Method to measure how much is matched again.

**Fetch if** designing the profiling mode suggested with paper 13.

### 44. [Parsing Expression Grammar as a Primitive Recursive-Descent Parser with Backtracking](http://www.romanredz.se/papers/FI2007.pdf)

Roman R. Redziejowski. Fundamenta Informaticae 79, 2007. 5,000 words, `2007-redziejowski-primitive-parser.txt`.

**Key points.** Java 1.5 parser without memoization, run on real programs. Only 0.2% of the calls backtrack, over 3.8 bytes on average (309 at most), and 16% of the calls repeat a previous one. Linear in practice.

**For Peggy.** More evidence in favour of little memoization.

**Fetch if** you need the detailed tables.

### 45. [Indentation-Sensitive Parsing for Parsec](https://www.cs.tufts.edu/~nr/cs257/archive/michael-adams/layout-parsing-combinators.pdf)

Michael D. Adams, Ömer S. Ağacan. Haskell 2014. 12,000 words, `2014-adams-indentation.txt`.

**Key points.** Indentation as part of the grammar, for top-down parsers. Each terminal or rule is annotated with a relation between its column and that of its parent (`=`, `>`, `>=`, or any), and `|e|` aligns `e` on its first token. The parser keeps the range of possible columns. About twice as slow as hand-written code in Idris, or equal if checked as rarely.

**For Peggy.** Only for languages such as Python or Haskell. Alternative to the symbol tables of paper 31.

**Fetch if** adding indentation with relations.

### 46. [Indentation-Sensitive Parsers for Free-Form Languages](https://sol.sbc.org.br/index.php/sblp/article/view/36947)

Sérgio Queiroz de Medeiros, Hugo Musso Gualandi. SBLP 2025. 6,000 words, `2025-medeiros-free-form-indentation.txt`.

Download with `curl -sSL -e https://sol.sbc.org.br/index.php/sblp/article/view/36947 https://sol.sbc.org.br/index.php/sblp/article/download/36947/36732 -o paper.pdf`.

**Key points.** Applies paper 45 to languages where indentation is optional: a violation gives a warning instead of a failure. `if_stmt <- 'if'= exp> '{'> block> '}'=` means that `}` is in the column of `if`, and the rest further right; `block <- (|stmt|=)*` aligns statements. Spaces are declared apart and ignored. The result of a match also carries the set of possible columns, the warnings, and whether an alignment is pending. Only columns count, not lines, so some odd layouts are accepted.

On the 468 Lua files of awesome (36,420 lines): 707 warnings, 59.6% of the files without any. On an invalid file, the warnings help to find a missing `end`. [Artifact](https://doi.org/10.5281/zenodo.16949539).

**For Peggy.** An idea for diagnostics which do not stop parsing. Warnings must be undone when backtracking, and stored in memoized results.

**Fetch if** you need the semantics of `|e|` with nested rules (Figure 2).

### 47. [Bounded Seas](https://scg.unibe.ch/assets/archive/papers/Kurs15a-BoundedSeas.pdf)

Jan Kurš et al. Computer Languages, Systems & Structures 44, 2015. 13,000 words, `2015-kurs-bounded-seas.txt`.

**Key points.** Parses only the interesting parts of a text, and skips the rest. A *bounded sea* around an expression skips "water" until the island, or until something which can follow it, computed from the grammar. Unlike a hand-written `(!x .)*`, it does not have to be adapted to each context. Tried on method names in Java and Ruby.

**For Peggy.** A possible feature, to extract data from code. The boundary is close to what `retried_rules()` computes as what can follow a rule.

**Fetch if** implementing it: overlapping and nullable islands need care.

### 48. [Lake Symbols for Island Parsing](https://arxiv.org/pdf/2010.16306)

Katsumi Okuda, Shigeru Chiba. The Art, Science, and Engineering of Programming 5, 2020. 13,000 words, `2020-okuda-lake-symbols.txt`.

**Key points.** Same goal as paper 47. A wildcard symbol in a rule stands for anything which is not expected next, and may itself contain islands. Translated to an ordinary PEG beforehand. Shortens partial grammars for Java and Python.

**For Peggy.** Needs no change to the engine, only to the conversion of grammars.

**Fetch if** implementing it: the translation algorithm is given in full.

### 49. [LL(*): The Foundation of the ANTLR Parser Generator](https://www.antlr.org/papers/LL-star-PLDI11.pdf)

Terence Parr, Kathleen Fisher. PLDI 2011. 10,000 words, `2011-parr-ll-star.txt`.

**Key points.** ANTLR 3. For each choice, static analysis builds an automaton which reads as many tokens as needed to decide, possibly in cycles, and falls back to backtracking only when that fails. Removes almost all backtracking in practice, which also gives better errors.

**For Peggy.** Ideas to go further than one character of lookahead.

**Fetch if** first-character tests prove too weak, and after paper 7.

### 50. [Adaptive LL(*) Parsing: The Power of Dynamic Analysis](https://www.antlr.org/papers/allstar-techreport.pdf)

Terence Parr, Sam Harwell, Kathleen Fisher. OOPSLA 2014. 18,000 words, `2014-parr-adaptive-ll.txt`.

**Key points.** ANTLR 4. Same idea, but the analysis runs while parsing, on the inputs really seen, and its results are cached. Accepts any grammar without indirect or hidden left recursion. Linear in practice for 8 languages, O(n^4) in theory, and within 20% of the parser of the Java compiler.

**For Peggy.** Different formalism, but a strong baseline to compare with. Also explains how ANTLR handles direct left recursion, useful with paper 11.

**Fetch if** importing ANTLR grammars with left recursion.

### 51. [An Efficient Parsing Machine for PEGs](https://www.cs.ru.nl/bachelors-theses/2018/Jos_Craaijo___4481674___An_efficient_parsing_machine_for_PEGs.pdf)

Jos Craaijo. Bachelor thesis, Radboud University, 2018. 19,000 words, `2018-craaijo-jit-parsing-machine.txt`.

**Key points.** PEG machine designed for JIT compilation, in C#. Bounds are checked once for several characters, tests take an offset instead of advancing each time, and character sets are left to the back end. As fast as regular expression libraries. Also adds parameterized and inlined rules.

**For Peggy.** Only if Peggy generates native code again. Inlining small rules is useful anyway.

**Fetch if** generating code.

### 52. [Left Recursion by Recursive Ascent](http://www.romanredz.se/papers/Springer2022.pdf)

Roman R. Redziejowski. Studies in Computational Intelligence, Springer, 2023. 7,000 words, `2023-redziejowski-recursive-ascent.txt`.

**Key points.** Rewrites left-recursive rules to a "dual grammar" which is not left-recursive, and rebuilds the original tree from the bottom with semantic actions. Nothing special is needed at run time. Empty strings are not supported.

**For Peggy.** Alternative to growing a seed, for generated parsers.

**Fetch if** generating code for left-recursive rules.

## 4. Background

### 53. [From Regexes to Parsing Expression Grammars](https://arxiv.org/pdf/1210.4992)

Sérgio Medeiros, Fabio Mascarenhas, Roberto Ierusalimschy. Science of Computer Programming 93, 2014. 14,000 words, `2014-medeiros-regexes-to-pegs.txt`.

**Key points.** Translates regular expressions to PEGs, by passing to each part what follows it. Covers lazy and possessive repetitions, atomic groups and lookahead.

**For Peggy.** Useful only to import regular expressions, or to check a conversion to `re`.

**Fetch if** doing either of these.

### 54. [Simplified Parsing Expression Derivatives](https://arxiv.org/pdf/1808.08893)

Aaron Moss. arXiv preprint, 2018. 8,000 words, `2018-moss-simplified-derivatives.txt`.

**Key points.** Recognizes PEGs with derivatives, trying all alternatives at once instead of backtracking. 40% to 50% faster than paper 55, with memory independent of the input. Packrat parsing is somewhat faster, but uses up to 300 times more memory. Does not build trees.

**For Peggy.** Slower in practice than the usual algorithms.

**Fetch if** memory matters more than anything else.

### 55. [Derivatives of Parsing Expression Grammars](https://arxiv.org/pdf/1405.4841)

Aaron Moss. AFL 2017, EPTCS 252. 9,000 words, `2017-moss-derivatives.txt`.

**Key points.** First version of the previous one. Quartic time and cubic space in the worst case, linear and constant on usual inputs. Explains why plain recursive descent does well on real inputs: nesting and the number of alternatives are bounded.

**For Peggy.** Another argument for little memoization.

**Fetch if** you need that analysis (section 5).

### 56. [Runtime-Extensible Parsers](https://vldb.org/cidrdb/papers/2025/p18-muhleisen.pdf)

Hannes Mühleisen, Mark Raasveldt. CIDR 2025. **Browser only.** 6,000 words, `2025-muhleisen-runtime-extensible.txt`.

**Key points.** Argues that databases should replace their Yacc parsers by PEGs interpreted at run time. Extensions can then add statements (`UNPIVOT t1 ON (c1, c2)`), or change a rule inside `SELECT`, by changing the grammar when they are loaded, without generating nor compiling anything. A prototype with cpp-peglib parses the TPC-H and TPC-DS queries; it is slower than the Yacc parser. Open questions: the order in which extensions are loaded should not matter, and what actions may do. The authors of DuckDB planned to adopt it.

**For Peggy.** Example of use. Peggy can already load grammars at run time; what is missing is a way to extend or replace rules of an existing grammar.

**Fetch if** never, the [article by the authors](https://duckdb.org/2024/11/22/runtime-extensible-parsers.html) says the same and can be downloaded.

### 57. [Parsing Expression GLL](https://arxiv.org/pdf/2205.04600)

Aaron Moss, Brynn Harrington, Emily Hoppe. arXiv preprint, 2022. 4,000 words, `2022-moss-peg-gll.txt`.

**Key points.** Extends the GLL algorithm with ordered choice and predicates, so that a grammar can mix them with unordered choice.

**For Peggy.** No performance results.

**Fetch if** ambiguous grammars ever have to be supported.

### 58. [Object Parsing Grammars with Composition](https://www.scitepress.org/Papers/2021/105583/105583.pdf)

Stefan Sobernig. ICSOFT 2021. 9,000 words, `2021-sobernig-object-parsing-grammars.txt`.

**Key points.** PEGs whose rules directly build objects, and can be composed: union of grammars, and transformations such as extracting or renaming rules. Discusses how composition hides alternatives.

**For Peggy.** If Peggy gets grammar modules.

**Fetch if** designing how grammars are composed.

### 59. [Advanced LPeg Techniques: A Dual Case Study Approach](https://arxiv.org/pdf/2507.01272)

Zixuan Zhu. arXiv preprint, 2025. 10,000 words, `2025-zhu-advanced-lpeg.txt`.

**Key points.** Two parsers optimized with LPeg: JSON, up to 125 MB/s, by limiting allocations, and glob patterns, by avoiding exponential backtracking.

**For Peggy.** Grammar tuning rather than engine design.

**Fetch if** writing a fast JSON grammar.

### 60. [parboiled2: A Macro-Based Approach for Effective Generators of Parsing Expressions Grammars in Scala](https://arxiv.org/pdf/1907.03436)

Alexander A. Myltsev. arXiv preprint, 2019. 8,000 words, `2019-myltsev-parboiled2.txt`.

**Key points.** Scala library which expands grammars with macros to efficient code at compile time, and checks with types what rules push on a value stack.

**For Peggy.** Little applies to Python.

**Fetch if** never.

### 61. [Alignment Elimination from Adams' Grammars](https://arxiv.org/pdf/1706.06497)

Härmel Nestra. MFCS 2017. 9,000 words, `2017-nestra-alignment-elimination.txt`.

**Key points.** Rewrites the indentation grammars of paper 45 to remove the alignment operator `|e|`, which simplifies the parser.

**For Peggy.** Only together with paper 45.

**Fetch if** implementing that paper.

### 62. [The Computational Power of Parsing Expression Grammars](https://arxiv.org/pdf/1902.08272)

Bruno Loff, Nelma Moreira, Rogério Reis. Journal of Computer and System Sciences 111, 2020. 17,000 words, `2020-loff-computational-power.txt`.

**Key points.** Defines "scaffolding automata", which have exactly the power of PEGs. Gives PEGs for surprising languages, such as palindromes whose length is a power of two, and shows that there is no pumping lemma for PEGs.

**For Peggy.** Theory. The unusual grammars could be amusing tests.

**Fetch if** looking for such tests (section 3).

### 63. [Computational Model for Parsing Expression Grammars](https://arxiv.org/pdf/2406.14911)

Alexander Rubtsov, Nikita Chudinov. MFCS 2024. 13,000 words, `2024-rubtsov-computational-model.txt`.

**Key points.** Another equivalent model: a deterministic pushdown automaton which can go back to where a symbol was pushed. Gives closure properties of the languages defined by PEGs.

**For Peggy.** Theory.

**Fetch if** never.

### 64. [Separating Parsing Expression Grammars using Cell-Probe Lower Bounds](https://arxiv.org/pdf/2608.29592)

Jungyeom Kim. arXiv preprint, 2026. 13,000 words, `2026-kim-cell-probe.txt`.

**Key points.** Proves that some context-free languages have no PEG, which was an open question, and that the languages defined by PEGs are not closed under reversal, concatenation or repetition. Formalized in Lean 4.

**For Peggy.** Theory. Settles that not every CFG can be converted.

**Fetch if** never.

## Not included

Published before 2007, but still worth reading:

* [Parsing Expression Grammars: A Recognition-Based Syntactic Foundation](https://pdos.csail.mit.edu/~baford/packrat/popl04/peg-popl04.pdf),
  Bryan Ford, POPL 2004: the definition of PEGs.
* [Packrat Parsing: Simple, Powerful, Lazy, Linear Time](https://arxiv.org/abs/cs/0603077),
  Bryan Ford, ICFP 2002.
* Better Extensibility through Modular Syntax, Robert Grimm, PLDI 2006: the
  optimizations of Rats!.
* [Modular Syntax Demands Verification](https://www.irif.fr/~schmitz/pub/modular.pdf),
  Sylvain Schmitz, 2006: origin of the checks for hidden alternatives.

## Licences

Most of these texts are under copyright and may not be redistributed without
permission: arXiv's default licence does not grant that right, two papers require
permission from ACM, and no licence was found for most others. Only 5 have a Creative
Commons licence. The text copies are therefore kept out of git: **do not commit them**.
Their `Licence:` line says what is known.
