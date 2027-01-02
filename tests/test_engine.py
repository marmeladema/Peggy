import contextlib
import io
import unittest
import unittest.mock

import peggy
from peggy.chars import CharacterSet
from peggy.nodes import compile_grammar
from peggy.tree import Tree


def text(data, **kwargs):
	return {'type': 'STRING', 'ast': 'VOID', 'data': data, **kwargs}


def call(rule, **kwargs):
	return {'type': 'CALL', 'ast': 'BUILD', 'data': rule, **kwargs}


def sequence(*nodes, **kwargs):
	return {'type': 'SEQUENCE', 'ast': 'SKIP', 'data': list(nodes), **kwargs}


def choice(*nodes, **kwargs):
	return {'type': 'CHOICE', 'ast': 'SKIP', 'data': list(nodes), **kwargs}


def rule(node, ast = 'BUILD'):
	return {'type': 'RULE', 'ast': ast, 'data': node}


class TestEngine(unittest.TestCase):
	"""
	Check what can be written in JSON but not in the other grammar formats.
	"""

	def tree(self, node, data):
		children = [self.tree(child, data) for child in node.children]
		return (node.rule, children or peggy.astdata(node, data))

	def check(self, grammar, data, length, *expected):
		with self.subTest(grammar = grammar, data = data):
			result = peggy.Peggy(grammar).parse(data, 'S')
			self.assertEqual(result.error, length is None)
			self.assertEqual(result.length, length or 0)
			self.assertEqual(
			    [self.tree(node, data) for node in result.nodes], list(expected)
			)

	def test_repeat_bounds(self):
		grammar = {'S': rule(text('a', min = 2, max = 3))}
		self.check(grammar, 'a', None)
		self.check(grammar, 'aa', 2, ('S', 'aa'))
		self.check(grammar, 'aaaa', 3, ('S', 'aaa'))

	def test_repeat_with_predicate(self):
		# the predicate applies to the whole repetition
		grammar = {
		    'S':
		    rule(
		        sequence(
		            text('a', min = 2, max = 2, predicate = False), text('a')
		        )
		    )
		}
		self.check(grammar, 'ab', 1, ('S', 'a'))
		self.check(grammar, 'aa', None)

	def test_skipped_rule(self):
		grammar = {
		    'S': rule(sequence(call('A'), call('A'))),
		    'A': rule(sequence(call('B'), call('B')), 'SKIP'),
		    'B': rule(text('b')),
		}
		self.check(grammar, 'bbbb', 4, ('S', [('B', 'b')] * 4))
		grammar['S']['ast'] = 'SKIP'
		self.check(grammar, 'bbbb', 4, *[('B', 'b')] * 4)

	def test_tree_without_rule(self):
		pair = sequence(call('B'), call('B', min = 0), ast = 'BUILD')
		grammar = {'S': rule(sequence(pair, text('c'))), 'B': rule(text('b'))}
		self.check(
		    grammar, 'bbc', 3, ('S', [(None, [('B', 'b'), ('B', 'b')])])
		)
		pair['ast'] = 'PRUNE'
		self.check(grammar, 'bc', 2, ('S', [('B', 'b')]))

		stdout = io.StringIO()
		with contextlib.redirect_stdout(stdout):
			result = peggy.Peggy(grammar).parse('bbc', 'S')
			peggy.astprint(result.nodes[0], 'bbc')
		self.assertEqual(
		    stdout.getvalue().splitlines(), [
		        "S[0:3]",
		        "+--[0:2]",
		        "   +--B[0:1]<'b'>",
		        "   +--B[1:2]<'b'>",
		    ]
		)

	def test_empty_groups(self):
		self.check({'S': rule(sequence(sequence(), text('a')))}, 'a', 1, ('S', 'a'))
		self.check({'S': rule(choice(choice(), text('a')))}, 'a', 1, ('S', 'a'))
		self.check({'S': rule(choice())}, 'a', None)

	def test_void_rule(self):
		grammar = {
		    'S': rule(sequence(call('A'), call('B'))),
		    'A': rule(sequence(call('B'), call('B')), 'VOID'),
		    'B': rule(call('C')),
		    'C': rule(text('c')),
		}
		self.check(grammar, 'ccc', 3, ('S', [('B', [('C', 'c')])]))
		with unittest.mock.patch('peggy.engine.Tree', side_effect = Tree) as tree:
			peggy.Peggy(grammar).parse('cc', 'A')
		self.assertEqual(tree.call_count, 0)

	def test_void_call(self):
		# the result found without any tree cannot be used by the second call
		for first in (
		    call('B', ast = 'VOID'), call('V'), call('B', predicate = True)
		):
			grammar = {
			    'S': rule(
			        choice(
			            sequence(first, text('x')), sequence(call('B'), text('y'))
			        )
			    ),
			    'V': rule(call('B'), 'VOID'),
			    'B': rule(call('C')),
			    'C': rule(text('c')),
			}
			self.check(grammar, 'cy', 2, ('S', [('B', [('C', 'c')])]))
			# nor can trees be given by mistake in the opposite case
			grammar['S']['data']['data'].reverse()
			self.check(grammar, 'cy', 2, ('S', [('B', [('C', 'c')])]))

	def test_invalid_rule(self):
		with self.assertRaisesRegex(ValueError, '^S is not a rule$'):
			compile_grammar({'S': text('a')}, {'S': set()}, set())

	def test_furthest(self):
		grammar = {'S': rule(choice(text('a'), sequence(text('b'), text('c'))))}
		parser = peggy.Peggy(grammar)
		for data, furthest in (('x', 0), ('bx', 1), ('b', 1)):
			self.assertEqual(parser.parse(data, 'S').furthest, furthest)


class TestCharacterSet(unittest.TestCase):
	def test_lookup(self):
		characters = CharacterSet([97, 98, 0x3b1, 0x3b2])
		for i in range(2):
			for c, expected in (
			    ('a', True), ('c', False), ('\u03b1', True), ('\u03b3', False)
			):
				self.assertIs(characters[c], expected)
		# other characters would make it grow with the input
		self.assertEqual(characters, {'a': True, 'c': False})

	def test_unsorted(self):
		# grammars written as JSON are not always tidy
		characters = CharacterSet([0x4e10, 0x4e20, 120, 122, 97, 99, 98, 100])
		for first, last in ((97, 100), (120, 122), (0x4e10, 0x4e20)):
			for c in range(first, last + 1):
				self.assertTrue(characters[chr(c)])
			self.assertFalse(characters[chr(first - 1)])
			self.assertFalse(characters[chr(last + 1)])


if __name__ == '__main__':
	unittest.main()
