import json
import unittest

import peggy.grammars


class TestText(unittest.TestCase):
	def data(self, format, source):
		"""
		Data of the single node of rule S.
		"""
		ast = peggy.grammars.parse(format, source)
		self.assertFalse(ast.error)
		self.assertEqual(ast.length, len(source))
		grammar = peggy.grammars.convert(format, source, ast)
		return json.loads(grammar.json())['S']['data']['data']

	def check(self, format, source, expected):
		with self.subTest(format = format, source = source):
			self.assertEqual(self.data(format, source), expected)

	def test_literal(self):
		for format, arrow in (('waxeye', '<-'), ('pegjs', '=')):
			for quote in '\'"':
				for text, expected in (
				    ('\u00e9\u20ac\U0001f600', '\u00e9\u20ac\U0001f600'),
				    (r'\n\r\t\\\'\"', '\n\r\t\\\'"'),
				    (r'a\<41>\<ff>', 'aA\xff'),
				    (r'\\<41>', '\\<41>'),
				    (r'\\n', '\\n'),
				):
					source = 'S {} {}{}{}'.format(arrow, quote, text, quote)
					self.check(format, source, expected)

	def test_unicode_escape(self):
		self.check('pegjs', r"S = '\u00e9\u20AC'", '\u00e9\u20ac')
		self.check('pegjs', r"S = '\ud83d\ude00'", '\U0001f600')
		self.check('pegjs', r"S = '\\u0041'", '\\u0041')
		self.check('pegjs', r'S = [\u00e9]', [0xe9, 0xe9])

	def test_literal_followed_by_comment(self):
		self.check('waxeye', "S <- 'a' # it's\n", 'a')
		self.check('waxeye', 'S <- "a" /* b */', 'a')
		self.check('pegjs', "S = 'a' // it's\n", 'a')
		self.check('pegjs', 'S = "a" /* b */', 'a')

	def test_identifier_followed_by_comment(self):
		self.check('waxeye', "S <- B# note\nB <- 'b'", 'B')
		self.check('waxeye', "S <- B/* x */\nB <- 'b'", 'B')
		self.check('waxeye', "S# note\n <- 'b'", 'b')
		self.check('pegjs', "S = B// note\nB = 'b'", 'B')
		self.check('pegjs', "S/* x */ = B\nB = 'b'", 'B')

	def test_whitespace_literal(self):
		self.check('waxeye', "S <- ' ' ", ' ')
		self.check('pegjs', "S = ' ' ", ' ')

	def test_char_class(self):
		for format, arrow in (('waxeye', '<-'), ('pegjs', '=')):
			self.check(format, 'S {} [\u00e9]'.format(arrow), [0xe9, 0xe9])
			self.check(format, r'S {} [a-\<ff>]'.format(arrow), [0x61, 0xff])
			self.check(format, r'S {} [\-\]]'.format(arrow), [45, 45, 93, 93])
			# overlapping, adjacent and reversed intervals
			self.check(format, 'S {} [c-ea-dfz-x]'.format(arrow), [0x61, 0x66])

	def test_json(self):
		for source in (
		    '"\u00e9\u20ac\U0001f600"', r'"\u00e9\ud83d\ude00\ud83d"',
		    r'"\"\\\/\b\f\n\r\t"', r'"\\u0041\\n"', '""'
		):
			with self.subTest(source = source):
				ast = peggy.grammars.parse('json', source)
				self.assertEqual(ast.length, len(source))
				convert = peggy.grammars.all['json']['convert']
				self.assertEqual(
				    convert(ast.nodes[0], source), json.loads(source)
				)
