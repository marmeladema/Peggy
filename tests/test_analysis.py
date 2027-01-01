import contextlib
import io
import json
import os
import unittest
import warnings

import peggy.convert
import peggy.grammars
from peggy.analysis import (
    AmbiguityWarning, ambiguous_rules, mutually_recursive_rules, retried_rules
)

grammars = os.path.join(os.path.dirname(__file__), 'grammars')


def analyze(source):
	ast = peggy.grammars.parse('waxeye', source)
	assert not ast['error'] and ast['length'] == len(source)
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
		self.assertEqual(ast['length'], len(source))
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
					self.assertEqual(parser.parse(data, 'S')['length'], len(data))
					counts.append(parser._count)
				self.assertLess(counts[1], counts[0] * 2.5)

	def test_json(self):
		tree = peggy.grammars.all['json']['tree']
		self.assertEqual(retried_rules(tree), {'Escaped'})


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
