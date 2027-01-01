import re

import peggy

escape_chars = {
    'a': '\a',
    'b': '\b',
    'f': '\f',
    'n': '\n',
    'r': '\r',
    't': '\t',
    'v': '\v',
    '\\': '\\',
    '/': '/',
    '"': '"',
    '\'': '\'',
    '-': '-',
    ']': ']',
}

escape_regex = re.compile(
    r'\\<(?P<hex>[0-9A-Fa-f]{2})>'
    r'|(?P<unicode>(?:\\u[0-9A-Fa-f]{4})+)'
    r'|\\(?P<char>.)', re.DOTALL
)


def unescape(text):
	"""
	Decode the escape sequences of all the grammar formats: \\n, \\<0A>, \\u000A.

	It is up to each grammar to only accept the ones it supports.
	"""

	def replace(match):
		if match['hex']:
			return chr(int(match['hex'], 16))
		if match['unicode']:
			# decode consecutive escapes at once, as characters outside of the
			# basic multilingual plane are written as a pair of surrogates
			units = bytes.fromhex(match['unicode'].replace('\\u', ''))
			return units.decode('utf-16-be', 'surrogatepass')
		return escape_chars[match['char']]

	return escape_regex.sub(replace, text)


def literal2text(ast, data):
	"""
	Text of a literal, whose children are its possibly escaped characters.

	The node itself also covers the quotes and any following comment.
	"""
	return unescape(
	    ''.join(peggy.astdata(child, data) for child in ast['children'])
	)


def char2code(ast, data):
	return ord(unescape(peggy.astdata(ast, data)))


def identifier2text(ast, data):
	"""
	Name of an identifier, whose node also covers any following comment.
	"""
	return re.match('[a-zA-Z0-9_-]+', peggy.astdata(ast, data))[0]
