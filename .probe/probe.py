def add(a, b):
    return a + b


def count_lines(path):
    with open(path) as f:
        return len(f.readlines())
