import json
import unittest

import peggy
import peggy.grammars


def strip_lookahead(node):
	if isinstance(node, dict):
		return {
		    key: strip_lookahead(value)
		    for key, value in node.items() if key != 'lookahead'
		}
	if isinstance(node, list):
		return [strip_lookahead(value) for value in node]
	return node


class TestLookahead(unittest.TestCase):
	def convert(self, source):
		ast = peggy.grammars.parse('waxeye', source)
		self.assertFalse(ast['error'])
		self.assertEqual(ast['length'], len(source))
		return json.loads(peggy.grammars.convert('waxeye', source, ast).json())

	def check(self, source, data, length):
		"""
		Check the length matched by rule S, or None if it must fail, both with
		and without lookahead.
		"""
		grammar = self.convert(source)
		for lookahead in (True, False):
			with self.subTest(data = data, lookahead = lookahead):
				if not lookahead:
					grammar = strip_lookahead(grammar)
				ast = peggy.Peggy(grammar).parse(data, 'S')
				self.assertEqual(ast['error'], length is None)
				if length is not None:
					self.assertEqual(ast['length'], length)

	def test_negative_predicate(self):
		self.check("S <- !'ab' .", 'ac', 1)
		self.check("S <- !'ab' .", 'ab', None)
		self.check("S <- !('a' !'b') .", 'ab', 1)
		self.check("S <- !('a' !'b') .", 'ac', None)

	def test_positive_predicate(self):
		self.check("S <- &'ab' .", 'ab', 1)
		self.check("S <- &'ab' .", 'ac', None)

	def test_nullable(self):
		self.check("S <- A 'b'\nA <- ?'a'", 'b', 1)
		self.check("S <- A 'b'\nA <- ?'a'", 'ab', 2)
		self.check("S <- A 'b'\nA <- ?'a'", 'c', None)

	def test_indirect_left_recursion(self):
		self.check("S <- B 'x' | 'a'\nB <- S | 'b'", 'ax', 2)

	def test_rejected_rule_during_left_recursion(self):
		self.check("S <- S '+' N | !M N\nM <- 'm'\nN <- [0-9]", '1+2', 3)

	def test_case_insensitive(self):
		self.check('S <- "ab"', 'AB', 2)
		self.check('S <- "ab"', 'aB', 2)
		# KELVIN SIGN is lowered to 'k'
		self.check('S <- "k"', '\u212a', 1)

	def test_ranges(self):
		grammar = self.convert("S <- A | 'z'\nA <- *'x' [0-9]")
		self.assertEqual(
		    grammar['S']['lookahead'], [48, 57, 120, 120, 122, 122]
		)
		self.assertEqual(grammar['A']['lookahead'], [48, 57, 120, 120])

	def test_recomputed_when_converting(self):
		grammar = self.convert("S <- 'a'")
		grammar['S']['lookahead'] = [98, 98]
		parser = peggy.Peggy(grammar)
		parser.compute_lookahead()
		self.assertEqual(parser.parse('a', 'S')['length'], 1)
