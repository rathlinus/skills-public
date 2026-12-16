"""Minimal S-expression parser / serializer for KiCad files (Teelicht build scripts)."""
import re


class Str(str):
    """A quoted string atom."""
    pass


_TOKEN = re.compile(r'\s*(?:(\()|(\))|("(?:[^"\\]|\\.)*")|([^\s()"]+))', re.S)


def parse(text):
    """Parse a single top-level S-expression into nested lists of atoms."""
    pos = 0
    stack = [[]]
    n = len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            lst = stack.pop()
            stack[-1].append(lst)
        elif m.group(3):
            s = m.group(3)[1:-1]
            s = s.replace('\\"', '"').replace('\\\\', '\\')
            stack[-1].append(Str(s))
        else:
            stack[-1].append(m.group(4))
    root = stack[0]
    return root[0] if len(root) == 1 else root


def _atom(a):
    if isinstance(a, Str):
        return '"' + a.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return str(a)


def dump(node, indent=0):
    """Serialize with KiCad-like indentation (tabs, one child list per line)."""
    if not isinstance(node, list):
        return _atom(node)
    pad = '\t' * indent
    # inline if no nested lists
    if all(not isinstance(c, list) for c in node):
        return pad + '(' + ' '.join(_atom(c) for c in node) + ')'
    out = pad + '('
    first = True
    head_atoms = []
    i = 0
    # leading atoms on the same line
    while i < len(node) and not isinstance(node[i], list):
        head_atoms.append(_atom(node[i]))
        i += 1
    out += ' '.join(head_atoms)
    lines = [out]
    for c in node[i:]:
        if isinstance(c, list):
            lines.append(dump(c, indent + 1))
        else:
            lines.append(pad + '\t' + _atom(c))
    lines.append(pad + ')')
    return '\n'.join(lines)


def find_block(text, head, name):
    """Return the text of the first block '(head "name" ...)' in text (paren matched)."""
    key = '(%s "%s"' % (head, name)
    i = text.find(key)
    if i < 0:
        raise KeyError('%s %s not found' % (head, name))
    # make sure the key is followed by whitespace or ')' (avoid prefix matches)
    while i >= 0 and text[i + len(key)] not in ' \t\r\n)':
        i = text.find(key, i + 1)
    if i < 0:
        raise KeyError('%s %s not found' % (head, name))
    depth = 0
    j = i
    in_str = False
    while True:
        c = text[j]
        if in_str:
            if c == '\\':
                j += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
        j += 1


def children(node, head):
    return [c for c in node if isinstance(c, list) and c and c[0] == head]


def child(node, head):
    cs = children(node, head)
    return cs[0] if cs else None
