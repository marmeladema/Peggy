import contextlib
import io
import json
import os
import unittest
import unittest.mock
import warnings

import peggy.convert
import peggy.grammars
from peggy.analysis import (
    AmbiguityWarning, COMPARED, SharedRules, ambiguous_rules,
    mutually_recursive_rules, retried_rules
)
from peggy.tree import Tree

grammars = os.path.join(os.path.dirname(__file__), 'grammars')


def convert(source):
	ast = peggy.grammars.parse('waxeye', source)
	assert not ast.error and ast.length == len(source)
	return peggy.grammars.convert('waxeye', source, ast)


def analyze(source):
	with warnings.catch_warnings():
		warnings.simplefilter('ignore', AmbiguityWarning)
		parser = convert(source)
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

	def test_json(self):
		tree = peggy.grammars.all['json']['tree']
		self.assertEqual(retried_rules(tree), {'Escaped'})


class TestKeptTrees(unittest.TestCase):
	def test_not_matched_twice(self):
		"""
		Trees are created right away if they are needed after going back.
		"""
		rules = "\nL <- +I\nI <- [a-z] D\nD <- [0-9]"
		data = 'a1' * 100 + 'y'
		for source in (
		    "S <- !(L 'x') L 'y'",
		    "S <- &(L 'y') L 'y'",
		    "S <- &L L 'y'",
		    "S <- :L 'x' | L 'y'",
		    "S <- V 'x' | L 'y'\nV <: L",
		    "S <- !(B 'x') L 'y'\nB <- L 'z'",
		    "S <- V 'x' | B\nV <: L\nB <- L 'y'",
		    "S <- :B L 'y'\nB <- ?(L 'x')",
		    "S <- !(I L 'x') I L 'y'",
		    "S <- *(!(L 'x') L 'y')",
		    "S <- !(!(L 'x') L 'z') L 'y'",
		    "S <- (!:B | L) 'y'\nB <- L 'y'",
		    "S <- :B L 'y'\nB <: ?(L 'y' 'x') | :L L",
		):
			with self.subTest(source = source):
				ast = peggy.grammars.parse('waxeye', source + rules)
				parser = peggy.grammars.convert('waxeye', source + rules, ast)
				result = parser.parse(data, 'S')
				self.assertEqual(result.length, len(data))
				# 5 attempts for each pair of characters, and a few others
				self.assertLess(result.count, 100 * 5 + 30)
				node = result.nodes[0]
				while node.rule != 'L':
					node = node.children[-1]
				self.assertEqual(len(node.children) + (source.count('I L') > 0), 100)

	def test_useless_trees(self):
		# A is matched twice by V, but never for its trees
		source = "S <- :V\nV <- A 'x' | A 'y'\nA <- B\nB <- 'b'"
		ast = peggy.grammars.parse('waxeye', source)
		parser = peggy.grammars.convert('waxeye', source, ast)
		with unittest.mock.patch('peggy.engine.Tree', side_effect = Tree) as tree:
			self.assertEqual(parser.parse('by', 'S').length, 2)
		self.assertEqual(tree.call_count, 1)


class TestSharedRules(unittest.TestCase):
	def check(self, source, data, expected):
		"""
		Check the rules cached from the start, and that nothing else has to be
		matched twice: caching everything must hardly do better.
		"""
		with self.subTest(source = source):
			parser = convert(source)
			self.assertEqual(parser._shared, expected)
			ast = parser.parse(data, 'S')
			self.assertEqual(ast.length, len(data))
			parser = convert(source)
			parser._shared = parser._retried = set(parser._grammar)
			self.assertLess(ast.count, parser.parse(data, 'S').count * 1.02)

	def test_found(self):
		rules = "\nL <- +I\nI <- [a-z] D\nD <- [0-9]"
		data = 'a1' * 50 + 'y'
		for source, expected in (
		    ("S <- L 'x' | L 'y'", {'L'}),
		    ("S <- L 'x' | B\nB <- L 'y'", {'L'}),
		    ("S <- B | L 'y'\nB <- C 'z'\nC <- L 'x'", {'L'}),
		    ("S <- !(L 'x') L 'y'", {'L'}),
		    ("S <- ?(L 'x') L 'y'", {'L'}),
		    ("S <- *(L 'x') L 'y'", {'L'}),
		    ("S <- B L 'y'\nB <- ?(L 'x')", {'L'}),
		    ("S <- I L 'x' | I L 'y'", {'I', 'L'}),
		    ("S <- &'a' I L 'x' | I !'x' L 'y'", {'I', 'L'}),
		    ("S <- +I 'x' | +I 'y'", {'I'}),
		    ("S <- L 'x' | I L 'y'", {'I'}),
		    ("S <- [a-c] D L 'x' | 'a' D L 'y'", {'D', 'L'}),
		):
			self.check(source + rules, data, expected)

	def test_not_shared(self):
		# nothing is tried again, as the first character is enough to choose
		self.check("S <- A 'x' | B\nA <- 'a'\nB <- 'b'", 'b', set())

	def test_left_recursion(self):
		self.check("S <- S '+' T | T\nT <- N\nN <- [0-9]", '1+2+3', {'T'})

	def test_limit(self):
		# the analysis must stay fast, whatever the grammar is
		count = 150
		source = 'S <- ' + ' | '.join("A 'x' A 'y%d' S" % i for i in range(count))
		grammar = json.loads(convert(source + "\nA <- 'a' S 'b' | 'c'").json())
		with unittest.mock.patch('peggy.analysis.COMPARED_TOTAL', 1000):
			shared = SharedRules(grammar)
		self.assertLess(shared.steps, 1000 + COMPARED + 1)
		self.assertIn('A', shared.found)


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
