import os
import unittest
import warnings

import peggy
import peggy.grammars

peg_path = os.path.join(
    os.path.dirname(__file__), 'ECMAScript_no_unicode.peg'
)


class TestECMAScript(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		with open(peg_path, encoding = 'utf-8') as peg_fd:
			source = peg_fd.read()
		ast = peggy.grammars.parse('waxeye', source)
		assert not ast['error'] and ast['length'] == len(source)
		with warnings.catch_warnings():
			warnings.simplefilter('error')
			cls.parser = peggy.grammars.convert('waxeye', source, ast)

	def tree(self, node, data):
		"""
		Write a tree as Rule(child, ...), with the text of the leaves.
		"""
		rule = node['step']['data']
		children = [self.tree(child, data) for child in node['children']]
		if children:
			return '{}({})'.format(rule, ', '.join(children))
		text = peggy.astdata(node, data)
		return text if rule == 'IdentifierName' else rule + ':' + text

	def parse(self, data):
		ast = self.parser.parse(data, 'Program')
		self.assertFalse(ast['error'])
		self.assertEqual(ast['length'], len(data))
		if not data:
			return ''
		return ', '.join(
		    self.tree(child, data) for child in ast['nodes'][0]['children']
		)

	def check(self, data, expected):
		with self.subTest(data = data):
			self.assertEqual(self.parse(data), expected)

	def test_accepted(self):
		for data in (
		    '',
		    'a\nb\n',
		    'a\r\nb\rc',
		    '// c\nvar x; /* d */',
		    '// c\ra',
		    '/* a * b */ x',
		    '/* a\n */\n\n// b\n',
		    'if (a) { }\n\n',
		    'a\x0b=\x0cb\xa0+\tc',
		    'var iffy = 1, information = 2, newer, double;',
		    "var r = /a[/]\\/b/g, s = 'it\\'s', t = '\\u00e9\\x41\\0\\\n';",
		    "'é' // é",
		    'x = {a: 1, \'b\': 2, 3: 4,};',
		    'label: while (1) break label;',
		    "typeof a === 'b' ? 1 : 2",
		    "a instanceof B && 'x' in y",
		    'for (var i = 0; i < 10; i++) { x.y[i] = new Foo(1, 2).bar; }',
		    'switch (a) { case 1: b; default: c; case 2: }',
		    'try { a } catch (e) {} finally { b }',
		    '(function () { return })()',
		    'a = b\n++c',
		    'a.if',
		):
			with self.subTest(data = data):
				self.parse(data)

	def test_rejected(self):
		for data in (
		    'a b',
		    'f(a b)',
		    'if (a b',
		    'var if',
		    'throw',
		    'throw;',
		    'throw\na',
		    'throw /*\n*/ a',
		    'a /* */ b',
		    'a /* */ /* */ b',
		    'var 1a',
		    "'a\n'",
		    '/* a',
		    'VAR a;',
		    'IF (a) b;',
		    'x = {GET a() {}}',
		    'x = {SET a(b) {}}',
		    'x = {getter() {}}',
		    "'\\u12'",
		):
			with self.subTest(data = data):
				ast = self.parser.parse(data, 'Program')
				self.assertLess(ast['length'], len(data))

	def test_different_trees(self):
		"""
		Pruned nodes must not make different programs look the same.
		"""
		seen = {}
		for data in (
		    'a', '-a', '+a', '!a', '~a', '++a', '--a', 'a++', 'a--', 'typeof a',
		    'void a', 'delete a', 'new a', 'new a()', 'a()', 'a(b)', 'a[b]',
		    'a.b', 'a(b, c)', 'a[b, c]', 'a(b)(c)', '[a]', '[a,,]', '[,a]',
		    '{a}', '{}', 'x = {a: 1}', 'x = {get a() {}}', 'x = {set a(b) {}}',
		    'x = {}', 'var a', 'var a = b', 'a = b', 'throw a', 'return a',
		    'return', 'break', 'break a', 'continue', 'continue a',
		    'switch (a) {}', 'switch (a) { case b: }', 'switch (a) { default: b }',
		    'for (;;) a', 'for (a;;) b', 'for (;a;) b', 'for (;;a) b',
		    'for (var a;;) b', 'for (a in b) c', 'for (var a in b) c',
		    'while (a) b', 'do b; while (a);', 'if (a) b', 'with (a) b', 'a: b',
		    'function a() {}', 'function a(b) {}', 'function a() { b }',
		    '(function () {})', '(function a() {})', '(function (a) {})',
		    '(function () { a })', '/a/', '/a/g', "'a'", 'a, b', 'a; b',
		    'a || b', 'a && b', 'a | b', 'a ^ b', 'a & b', 'a + b', 'a - b',
		    'a < b', 'a in b', 'a == b', 'a << b', 'a * b', 'a / b',
		    'debugger', 'this', ';', 'null',
		):  # yapf: disable
			tree = self.parse(data)
			with self.subTest(data = data, tree = tree):
				self.assertNotIn(tree, seen)
			seen[tree] = data

	def test_expressions(self):
		self.check(
		    'a + b * -c',
		    'AdditiveExpr(a, AdditiveOp:+, MultiplicativeExpr('
		    'b, MultiplicativeOp:*, UnaryExpr(UnaryOp:-, c)))'
		)
		self.check(
		    '(a + b) * c',
		    'MultiplicativeExpr(AdditiveExpr(a, AdditiveOp:+, b), '
		    'MultiplicativeOp:*, c)'
		)
		self.check(
		    'new a(b).c[d]++',
		    'PostfixExpr(LeftHandSideExpr(NewOp:new, a, Arguments(b), '
		    'DotAccessor(c), BracketAccessor(d)), PostfixOp:++)'
		)
		self.check(
		    'a = b ? [c,, d] : /e[/]/g',
		    'AssignmentExpr(a, AssignmentOperator:=, ConditionalExpr('
		    'b, ArrayLiteral(ElementList(c, Elision:,, d)), '
		    'RegularExpressionLiteral(RegularExpressionBody:e[/], '
		    'RegularExpressionFlags:g)))'
		)

	def test_statements(self):
		self.check(
		    'function f(a , b) { return a }',
		    'FunctionDeclaration(f, FormalParameterList(a, b), '
		    'FunctionBody(ReturnStatement(a)))'
		)
		self.check(
		    'for (var a = b; c; d++) e()',
		    'ForStatement(ForInit(VariableDeclarationNoIn(a, b)), ForTest(c), '
		    'ForUpdate(PostfixExpr(d, PostfixOp:++)), '
		    'LeftHandSideExpr(e, Arguments:()))'
		)
		self.check('a\n: b', 'LabelledStatement(a, b)')
		self.check('a ? b\n: c', 'ConditionalExpr(a, b, c)')

	def test_semicolon_insertion(self):
		for blank in ('\n', ' \r\n', ' // c\n', '/*\n*/', ' /* */ /*\n*/ /* */ '):
			for data, count in (
			    ('a{}b', 2),
			    ('a{}++b', 2),
			    ('return{}a', 2),
			    ('break{}a', 2),
			    ('throw a{}b', 2),
			    ('a{};', 1),
			    ('a{}+ b', 1),
			    ('a{}(b)', 1),
			    ('if (a) b{}else c', 1),
			):
				data = data.format(blank)
				with self.subTest(data = data):
					ast = self.parser.parse(data, 'Program')
					self.assertEqual(ast['length'], len(data))
					self.assertEqual(
					    len(ast['nodes'][0]['children']), count
					)


if __name__ == '__main__':
	unittest.main()
