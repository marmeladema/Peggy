import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import peggy.__main__
import peggy.grammars


class TestPrune(unittest.TestCase):
	def parser(self, source):
		ast = peggy.grammars.parse('waxeye', source)
		self.assertFalse(ast['error'])
		self.assertEqual(ast['length'], len(source))
		return peggy.grammars.convert('waxeye', source, ast)

	def tree(self, node, data):
		"""
		Name of the rule and children of a node, or text of a leaf.
		"""
		children = [self.tree(child, data) for child in node['children']]
		return (node['step']['data'], children or peggy.astdata(node, data))

	def check(self, source, data, *expected):
		with self.subTest(source = source, data = data):
			ast = self.parser(source).parse(data, 'S')
			self.assertFalse(ast['error'])
			self.assertEqual(ast['length'], len(data))
			self.assertEqual(
			    [self.tree(node, data) for node in ast['nodes']], list(expected)
			)

	def test_several_children(self):
		source = "S <= N *([*/] N)\nN <- +[0-9]"
		self.check(source, '3*7', ('S', [('N', '3'), ('N', '7')]))

	def test_single_child(self):
		self.check("S <= N *([*/] N)\nN <- +[0-9]", '5', ('N', '5'))
		self.check("S <= :'(' S :')' | B\nB <- 'b'", '(((b)))', ('B', 'b'))

	def test_no_child(self):
		self.check("S <= 'a'", 'a', ('S', 'a'))
		self.check("S <- A 'b'\nA <= 'a'", 'ab', ('S', [('A', 'a')]))

	def test_chain(self):
		source = "S <- A\nA <= B ?('+' B)\nB <= C ?('*' C)\nC <- [0-9]"
		self.check(source, '1', ('S', [('C', '1')]))
		self.check(source, '1*2', ('S', [('B', [('C', '1'), ('C', '2')])]))
		self.check(
		    source, '1+2*3',
		    (
		        'S', [
		            (
		                'A', [
		                    ('C', '1'),
		                    ('B', [('C', '2'), ('C', '3')]),
		                ]
		            )
		        ]
		    )
		)

	def test_repetition(self):
		# each iteration is pruned on its own, without moving the next ones
		self.check(
		    "S <- *A\nA <= '(' *B ')'\nB <- [a-z]", '(a)(bc)()(d)',
		    (
		        'S', [
		            ('B', 'a'),
		            ('A', [('B', 'b'), ('B', 'c')]),
		            ('A', '()'),
		            ('B', 'd'),
		        ]
		    )
		)

	def test_position(self):
		ast = self.parser("S <- *A\nA <= '(' *B ')'\nB <- [a-z]").parse(
		    '(a)(bc)', 'S'
		)
		self.assertEqual(
		    [
		        (node['position'], node['length'])
		        for node in ast['nodes'][0]['children']
		    ], [(1, 1), (3, 4)]
		)

	def test_left_recursion(self):
		source = "S <= S '-' N | N\nN <- [0-9]"
		self.check(source, '1', ('N', '1'))
		self.check(
		    source, '1-2-3',
		    ('S', [('S', [('N', '1'), ('N', '2')]), ('N', '3')])
		)

	def test_other_modes(self):
		self.check("S <- :A B\nA <= B B\nB <- 'b'", 'bbb', ('S', [('B', 'b')]))
		self.check("S <- A B\nA <: P\nP <= B B\nB <- 'b'", 'bbb', ('S', [('B', 'b')]))
		self.check("S <- &A B\nA <= B\nB <- 'b'", 'b', ('S', [('B', 'b')]))

	def test_command_line(self):
		parser = self.parser("S <= N ?('+' N)\nN <- [0-9]")
		with tempfile.TemporaryDirectory() as directory:
			grammar = Path(directory, 'grammar.json')
			grammar.write_text(json.dumps(parser._grammar), 'utf-8')
			data = Path(directory, 'input.txt')
			data.write_text('1', 'utf-8')
			output = io.StringIO()
			with contextlib.redirect_stdout(output):
				status = peggy.__main__.main([str(grammar), 'S', str(data)])
		self.assertEqual(status, 0)
		self.assertIn("CALL:N[0:1]<'1'>", output.getvalue())


if __name__ == '__main__':
	unittest.main()
