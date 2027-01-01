import contextlib
import io
import unittest

import peggy
import peggy.grammars


def convert(source):
	ast = peggy.grammars.parse('waxeye', source)
	assert not ast.error and ast.length == len(source)
	return peggy.grammars.convert('waxeye', source, ast)


def tree(ast, data):
	"""
	Text of a node without any child, or its name followed by its children.
	"""
	if not ast.children:
		return peggy.astdata(ast, data)
	children = ' '.join(tree(child, data) for child in ast.children)
	return '{}({})'.format(ast.rule, children)


class TestLeftRecursion(unittest.TestCase):
	def check(self, source, data, expected, length = None):
		"""
		Check the tree of rule S, and that it covers the whole input unless a
		length is given.
		"""
		with self.subTest(source = source, data = data):
			ast = convert(source).parse(data, 'S')
			self.assertFalse(ast.error)
			if length is None:
				length = len(data)
			self.assertEqual(ast.length, length)
			self.assertEqual(tree(ast.nodes[0], data), expected)

	def test_empty_match(self):
		self.check("S <- S B | !'a'\nB <- 'b'", 'bb', 'S(S(b) b)')
		self.check("S <- S B | ?'a'\nB <- 'b'", 'bb', 'S(S(b) b)')
		self.check("S <- S B | ?'a'\nB <- 'b'", 'abb', 'S(S(a b) b)')
		self.check("S <- S B | ?'a'\nB <- 'b'", 'c', '', 0)

	def test_failure(self):
		self.assertTrue(convert("S <- S 'b' | 'a'").parse('b', 'S').error)
		self.assertTrue(convert("S <- S").parse('a', 'S').error)
		self.assertTrue(convert("S <- A\nA <- S | A").parse('a', 'S').error)

	def test_precedence_and_associativity(self):
		source = '\n'.join(
		    (
		        "S <- S [+\\-] T | T",
		        "T <- T [*/] F | F",
		        "F <- '(' S ')' | N",
		        "N <- [0-9]",
		    )
		)
		for data, expected in (
		    ('1', 'S(T(F(1)))'),
		    ('1-2-3', 'S(S(S(T(F(1))) T(F(2))) T(F(3)))'),
		    ('1+2*3', 'S(S(T(F(1))) T(T(F(2)) F(3)))'),
		    ('1*2+3', 'S(S(T(T(F(1)) F(2))) T(F(3)))'),
		    ('1*(2+3)', 'S(T(T(F(1)) F(S(S(T(F(2))) T(F(3))))))'),
		):
			self.check(source, data, expected)
		self.check(source, '1+2*', 'S(S(T(F(1))) T(F(2)))', 3)

	def test_indirect(self):
		source = '\n'.join(
		    (
		        "S <- Call | Index | Name",
		        "Call <- S '()'",
		        "Index <- S '[]'",
		        "Name <- [a-z]",
		    )
		)
		self.check(source, 'f()[]()', 'S(Call(S(Index(S(Call(S(f)))))))')
		self.check(source, 'f[][]', 'S(Index(S(Index(S(f)))))')

	def test_several_recursive_rules(self):
		self.check(
		    "S <- A | 'x'\nA <- A 'a' | S 'b'", 'xbab', 'S(A(S(A(A(x)))))'
		)
		self.check(
		    "S <- S '+' P | P\nP <- P '.' | S '!' | [0-9]", '1.!+2.',
		    'S(S(P(S(P(1)))) P(2))'
		)

	def test_mutually_recursive_rules(self):
		# the result of a rule must not depend on whether it was already matched
		# from scratch at the same position
		source = "S <- *A | 'b' S A\nA <- (S | [ab]) (S [ab])"
		self.assertEqual(convert(source).parse('abab', 'S').length, 4)
		source = "S <- *(A [ab])\nA <- +S"
		self.assertEqual(convert(source).parse('bab', 'S').length, 1)

	def test_deep_nesting_with_mutual_recursion(self):
		parser = convert(
		    "S <- C | I | P | [a-z]\nC <- S '(' S ')'\nI <- S '[' S ']'\n"
		    "P <- '(' S ')'"
		)
		counts = []
		for depth in (10, 20):
			data = 'f(' * depth + 'x' + ')' * depth
			ast = parser.parse(data, 'S')
			self.assertEqual(ast.length, len(data))
			counts.append(ast.count)
		self.assertLess(counts[1], counts[0] * 2.5)

	def test_deep_nesting(self):
		# the number of iterations must not explode with the depth
		parser = convert("S <- S '+' T | T\nT <- T '*' F | F\nF <- '(' S ')' | '1'")
		counts = []
		for depth in (20, 40):
			data = '(' * depth + '1' + ')' * depth
			ast = parser.parse(data, 'S')
			self.assertEqual(ast.length, len(data))
			counts.append(ast.count)
		self.assertLess(counts[1], counts[0] * 2.5)


class TestState(unittest.TestCase):
	def test_no_state(self):
		# nothing about the input is kept, whether it was parsed or not
		parser = convert("S <- 'a' S | 'b'")
		parser.parse('b', 'S')
		before = dict(vars(parser))
		for data in ('aab', 'aac'):
			parser.parse(data, 'S')
			self.assertEqual(vars(parser), before)

	def test_furthest(self):
		parser = convert("S <- A B\nA <- 'a'\nB <- 'b' 'c'")
		for data, furthest in (('c', 0), ('ac', 1), ('abd', 2), ('a', 1)):
			with self.subTest(data = data):
				ast = parser.parse(data, 'S')
				self.assertTrue(ast.error)
				self.assertEqual(ast.nodes, ())
				self.assertEqual(ast.furthest, furthest)

	def test_debug(self):
		parser = convert("S <- S 'b' | A\nA <- 'a'")
		parser._debug = True
		stdout = io.StringIO()
		with contextlib.redirect_stdout(stdout):
			self.assertEqual(parser.parse('ab', 'S').length, 2)
		lines = stdout.getvalue().splitlines()
		self.assertEqual(lines[0], 'S at 0')
		self.assertIn('  A at 0', lines)
		self.assertIn('  A at 0: matched up to 1', lines)
		self.assertEqual(lines[-1], 'S at 0: matched up to 2')
