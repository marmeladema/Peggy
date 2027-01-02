import contextlib
import io
import json
import os
import unittest
import warnings

import peggy.convert
import peggy.grammars
from peggy.analysis import (
    AmbiguityWarning, ambiguous_rules, first_chars_of_rules,
    mutually_recursive_rules, nullable_rules, retried_rules
)
from .util import count_lines

grammars = os.path.join(os.path.dirname(__file__), 'grammars')


def analyze(source):
	ast = peggy.grammars.parse('waxeye', source)
	assert not ast.error and ast.length == len(source)
	with warnings.catch_warnings():
		warnings.simplefilter('ignore', AmbiguityWarning)
		parser = peggy.grammars.convert('waxeye', source, ast)
	return ambiguous_rules(json.loads(parser.json()))


class TestAmbiguousRules(unittest.TestCase):
	def check(self, source, expected):
		with self.subTest(source = source):
			self.assertEqual(analyze(source), expected)

	def test_ambiguous(self):
		self.check("S <- S '-' S | 'n'", ['S'])
		self.check("S <- S S | 'n'", ['S'])
		self.check("S <- S ('+' | '-') S | 'n'", ['S'])
		self.check("S <- (S '-') (!'x' S) | 'n'", ['S'])
		self.check("S <- S +('-' S) | 'n'", ['S'])
		self.check("S <- S '?' S ':' S | 'n'", ['S'])

	def test_ambiguous_through_other_rules(self):
		self.check(
		    "S <- M | A | 'n'\nM <- S '*' S\nA <- S '+' S", ['M', 'A']
		)
		# 1+-2+3 is grouped as 1+(-(2+3))
		self.check("S <- S '+' T | T\nT <- '-' S | 'n'", ['S'])

	def test_ambiguous_with_nullable(self):
		self.check("S <- W S '-' S W | 'n'\nW <- *' '", ['S'])
		self.check("S <- S '-' S ?'!' &'x' | 'n'", ['S'])
		self.check("S <- ?'!' (S '-' S) | 'n'", ['S'])

	def test_not_ambiguous(self):
		for source in (
		    "S <- S '-' T | T\nT <- T '*' F | F\nF <- '(' S ')' | 'n'",
		    "S <- 'n' '^' S | 'n'",
		    "S <- S '[' S ']' | 'n'",
		    "S <- '(' S ')' S | 'n'",
		    "S <- '[' ?(S *(',' S)) ']' | 'n'",
		    "S <- ?'-' 'n' (S '-' S)",
		    "S <- T *('-' T)\nT <- 'n'",
		    "S <- S '-' !S 'n' | 'n'",
		    "S <- A W\nA <- S '-' 'n' | 'n'\nW <- *' '",
		    "S <- S '-' 'n' W | 'n'\nW <- *' '",
		):
			self.check(source, [])

	def test_builtin_grammars(self):
		for name, grammar in peggy.grammars.all.items():
			with self.subTest(name = name):
				self.assertEqual(ambiguous_rules(grammar['tree']), [])


class TestMutuallyRecursiveRules(unittest.TestCase):
	def check(self, source, expected):
		with self.subTest(source = source):
			ast = peggy.grammars.parse('waxeye', source)
			parser = peggy.grammars.convert('waxeye', source, ast)
			self.assertEqual(
			    mutually_recursive_rules(json.loads(parser.json())), expected
			)

	def test_rules(self):
		self.check("S <- 'a' S | 'b'", {'S': set()})
		self.check("S <- S 'a' | 'b'", {'S': {'S'}})
		self.check(
		    "S <- A | T\nA <- S 'a'\nT <- T 'b' | '(' S ')'", {
		        'S': {'S', 'A'},
		        'A': {'S', 'A'},
		        'T': {'T'},
		    }
		)

	def test_nullable_and_predicates(self):
		both = {'S': {'S', 'A'}, 'A': {'S', 'A'}}
		self.check("S <- ?'x' A | 'b'\nA <- S 'a'", both)
		self.check("S <- !A 'b'\nA <- S 'a'", both)
		self.check("S <- &'x' A | 'b'\nA <- S 'a'", both)


class TestRetriedRules(unittest.TestCase):
	def convert(self, source):
		ast = peggy.grammars.parse('waxeye', source)
		self.assertEqual(ast.length, len(source))
		return peggy.grammars.convert('waxeye', source, ast)

	def test_never_retried(self):
		for source in (
		    "S <- A | B\nA <- 'a' S\nB <- 'b'",
		    "S <- A *(',' A)\nA <- 'a'",
		    "S <- ?A B\nA <- 'a'\nB <- 'b'",
		    "S <- !A B\nA <- 'a'\nB <- 'b'",
		    "S <- '[' ?(S *(',' S)) ']' | 'n'",
		    "S <- (A 'a' | 'b') A\nA <- 'x'",
		):
			with self.subTest(source = source):
				self.assertEqual(retried_rules(self.convert(source)._grammar), set())

	def test_retried(self):
		# what S matches after the closing parenthesis is given along with it
		for source, tail in (
		    ("S <- A 'a' | A 'b'", 'b'),
		    ("S <- A 'a' | '(' S ')' | 'x'", ''),
		    ("S <- &(A 'a') A 'a'", 'a'),
		    ("S <- !(A 'a') A", ''),
		    ("S <- ?(A 'a') A", ''),
		    ("S <- *(A 'a') A", ''),
		    ("S <- B A\nB <- ?(A 'a')", ''),
		    ("S <- S 'a' | A", ''),
		):
			with self.subTest(source = source):
				parser = self.convert(source + "\nA <- '(' S ')' | 'x'")
				self.assertIn('A', retried_rules(parser._grammar))
				# twice as deep must not take more than about twice as long, while
				# it is exponential if A is not memoized
				counts = []
				for depth in (50, 100):
					data = '(' * depth + 'x' + tail + (')' + tail) * depth
					ast = parser.parse(data, 'S')
					self.assertEqual(ast.length, len(data))
					counts.append(ast.count)
				self.assertLess(counts[1], counts[0] * 2.5)

	def test_indirect(self):
		for source, expected in (
		    ("S <- A 'a' | A 'b'\nA <- B\nB <- C\nC <- 'x'", {'A', 'B', 'C'}),
		    # A is tried again after the second alternative, which matches nothing
		    ("S <- (A 'a' | ?'b') A\nA <- 'x'", {'A'}),
		    # only because they are left-recursive
		    ("S <- A 'a'\nA <- S 'b'", {'S', 'A'}),
		    # B can be followed by 'w', as it ends A which is followed by it in B
		    (
		        "S <- A\nA <- 'a' B\nB <- 'x' A 'w' | 'y' ?('w' C)\nC <- 'c'",
		        {'C'}
		    ),
		    # same with a single rule
		    ("S <- 'a' S 'w' | 'y' ?('w' C)\nC <- 'c'", {'C'}),
		):
			with self.subTest(source = source):
				self.assertEqual(
				    retried_rules(self.convert(source)._grammar), expected
				)

	def test_json(self):
		tree = peggy.grammars.all['json']['tree']
		self.assertEqual(retried_rules(tree), {'Escaped'})


class TestFirstChars(unittest.TestCase):
	def check(self, source, predicates, expected):
		with self.subTest(source = source, predicates = predicates):
			ast = peggy.grammars.parse('waxeye', source)
			parser = peggy.grammars.convert('waxeye', source, ast)
			rules = first_chars_of_rules(parser._grammar, predicates)
			self.assertEqual(rules['S'], expected)

	def test_recursive(self):
		# 'a' can only be first because S can match nothing
		a, b = ord('a'), ord('b')
		self.check("S <- S 'a' | ?'b'", False, (True, [a, b]))

	def test_predicates(self):
		a, b = ord('a'), ord('b')
		source = "S <- !A 'b'\nA <- 'a'"
		self.check(source, False, (False, [b, b]))
		self.check(source, True, (False, [a, b]))

	def test_unsorted(self):
		# grammars written as JSON are not always tidy
		node = {'type': 'RANGE', 'data': [120, 122, 97, 99, 98, 100]}
		grammar = {'S': {'type': 'RULE', 'data': node}}
		rules = first_chars_of_rules(grammar)
		self.assertEqual(rules, {'S': (False, [97, 100, 120, 122])})


class TestWideGrammars(unittest.TestCase):
	def test_linear(self):
		"""
		Many characters which are not next to each other cannot be merged.
		"""
		def text(i):
			return {'type': 'STRING', 'data': chr(1000 + i * 2)}

		def rule(kind, children):
			return {'type': 'RULE', 'data': {'type': kind, 'data': children}}

		def call(name):
			return {'type': 'CALL', 'data': name}

		def literals(count):
			return {'S': rule('CHOICE', [text(i) for i in range(count)])}

		def reversed_literals(count):
			return {'S': rule('CHOICE', [text(-i) for i in range(count)])}

		def optional_literals(count):
			children = [{**text(i), 'min': 0} for i in range(count)]
			return {'S': rule('SEQUENCE', children)}

		def callers(count):
			names = ['A{}'.format(i) for i in range(count)]
			grammar = {'S': rule('CHOICE', [call(name) for name in names])}
			for i, name in enumerate(names):
				grammar[name] = rule('SEQUENCE', [call('B'), text(i)])
			grammar['B'] = rule('CHOICE', [text(-1)])
			return grammar

		for create in (literals, reversed_literals, optional_literals, callers):
			for function in (first_chars_of_rules, retried_rules):
				with self.subTest(
				    grammar = create.__name__, function = function.__name__
				):
					short, long = (
					    count_lines(function, create(count)) for count in (40, 80)
					)
					self.assertGreater(short, 0)
					self.assertLess(long, short * 2.2)


class TestLongChains(unittest.TestCase):
	# Rules calling the next one, the last rule, and the start rule. The rules are
	# given their own number, the next one and the previous one.
	chains = (
	    ("A{} <- A{} 'x'", "'y'", "A0"),
	    ("A{} <- 'x' A{}", "'y'", "A0"),
	    # every rule can match nothing
	    ("A{} <- A{} ?'x'", "?'y'", "A0"),
	    # what follows the first rule also follows all the others
	    ("A{} <- 'x' A{}", "'y'", "A0 'z'"),
	    # every rule is recursive, at the same position or not
	    ("A{} <- A{} 'x'", "A0 'x' | 'y'", "A0"),
	    ("A{} <- 'x' A{}", "'x' A0 | 'y'", "A0 'z'"),
	    # every rule calls both the next one and the previous one
	    ("A{0} <- A{1} 'x' ?A{2}", "'y' ?A{2}", "A{0}"),
	    ("A{0} <- 'x' A{1} | 'y' A{2} 'x'", "'y' ?A{2}", "A{0} 'z'"),
	)

	def convert(self, chain, count):
		rule, last, start = chain
		numbers = [(i, i + 1, max(i - 1, 0)) for i in range(count + 1)]
		lines = ['S <- ' + start.format(*numbers[-1])]
		lines += [rule.format(*n) for n in numbers[:-1]]
		lines.append('A{} <- '.format(count) + last.format(*numbers[-1]))
		source = '\n'.join(lines)
		ast = peggy.grammars.parse('waxeye', source)
		self.assertEqual(ast.length, len(source))
		return peggy.grammars.convert('waxeye', source, ast)

	def test_linear(self):
		functions = (
		    nullable_rules,
		    first_chars_of_rules,
		    mutually_recursive_rules,
		    ambiguous_rules,
		    retried_rules,
		)
		for chain in self.chains:
			sizes = [self.convert(chain, n)._grammar for n in (40, 80)]
			for function in functions:
				# the time must not depend on the order of the rules either
				for order in (list, reversed):
					with self.subTest(
					    chain = chain,
					    function = function.__name__,
					    order = order.__name__
					):
						short, long = (
						    count_lines(function, dict(order(grammar.items())))
						    for grammar in sizes
						)
						self.assertGreater(short, 0)
						# it would tend to 4 times as much if it was quadratic
						self.assertLess(long, short * 2.2)

	def test_results(self):
		count = 50
		names = {'A{}'.format(i) for i in range(count + 1)}
		left, right, nullable, followed, left_cycle, right_cycle, both, _ = (
		    self.convert(chain, count) for chain in self.chains
		)
		for parser in (left, right, followed, left_cycle, right_cycle, both):
			self.assertEqual(nullable_rules(parser._grammar), set())
		self.assertEqual(nullable_rules(nullable._grammar), names | {'S'})

		x, y = ord('x'), ord('y')
		for parser, expected in (
		    (left, (False, [y, y])),
		    (nullable, (True, [x, y])),
		    (left_cycle, (False, [y, y])),
		    (both, (False, [y, y])),
		):
			rules = first_chars_of_rules(parser._grammar)
			nothing, _ = expected
			self.assertEqual(
			    rules.pop('A{}'.format(count)), (nothing, [y, y])
			)
			self.assertEqual(rules, dict.fromkeys(rules, expected))

		for parser in (left, right, nullable, followed, right_cycle, both):
			recursive = mutually_recursive_rules(parser._grammar)
			self.assertEqual(recursive, dict.fromkeys(names | {'S'}, set()))
		recursive = mutually_recursive_rules(left_cycle._grammar)
		self.assertEqual(recursive, {**dict.fromkeys(names, names), 'S': set()})
		self.assertEqual(retried_rules(left_cycle._grammar), names)

		for parser, data in (
		    (left, 'y' + 'x' * count),
		    (right, 'x' * count + 'y'),
		    (nullable, 'y' + 'x' * count),
		    (followed, 'x' * count + 'yz'),
		    (left_cycle, 'y' + 'x' * (count * 2 + 1)),
		    (right_cycle, 'x' * (count * 2 + 1) + 'yz'),
		    (both, 'yyx'),
		):
			result = parser.parse(data, 'S')
			self.assertFalse(result.error)
			self.assertEqual(result.length, len(data))

	def test_recursive_nullable(self):
		for source in ("S <- A | ?'x'\nA <- S ?'y'", "S <- A ?'y'\nA <- S | ?'x'"):
			with self.subTest(source = source):
				ast = peggy.grammars.parse('waxeye', source)
				parser = peggy.grammars.convert('waxeye', source, ast)
				self.assertEqual(nullable_rules(parser._grammar), {'S', 'A'})

	def test_order_of_rules(self):
		sources = {
		    name: grammar['tree'] for name, grammar in peggy.grammars.all.items()
		}
		for chain in self.chains:
			sources[chain] = self.convert(chain, 10)._grammar
		source = "S <- M | A | 'n'\nM <- S '*' S\nA <- S '+' S"
		ast = peggy.grammars.parse('waxeye', source)
		with warnings.catch_warnings():
			warnings.simplefilter('ignore', AmbiguityWarning)
			parser = peggy.grammars.convert('waxeye', source, ast)
		sources[source] = parser._grammar
		self.assertEqual(ambiguous_rules(parser._grammar), ['M', 'A'])
		for name, grammar in sources.items():
			backwards = dict(reversed(grammar.items()))
			with self.subTest(name = name):
				for function in (
				    nullable_rules, first_chars_of_rules,
				    mutually_recursive_rules, retried_rules
				):
					self.assertEqual(function(backwards), function(grammar))
				# these are given in the order of the grammar
				self.assertEqual(
				    ambiguous_rules(backwards), ambiguous_rules(grammar)[::-1]
				)


class TestWarning(unittest.TestCase):
	def convert(self, name):
		stdout, stderr = io.StringIO(), io.StringIO()
		with contextlib.redirect_stdout(stdout):
			with contextlib.redirect_stderr(stderr):
				peggy.convert.main(['waxeye', os.path.join(grammars, name)])
		json.loads(stdout.getvalue())
		return stderr.getvalue().splitlines()

	def test_command(self):
		lines = self.convert('calc_lr.peg')
		self.assertEqual(len(lines), 2)
		self.assertRegex(lines[0], '^Warning: Rule Product can call itself')
		self.assertRegex(lines[1], '^Warning: Rule Sum can call itself')
		self.assertEqual(self.convert('calc_prec.peg'), [])
