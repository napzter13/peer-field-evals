from peer_field_evals.answers import Run

N = 24
POSTS = {f"p{i:02}": f"apples pears plums number{i}" for i in range(N)}
GOOD = ["apples", "pears", "plums"]
OTHER = ["cars", "trains", "planes"]


def run(**sources) -> Run:
    """source=(model, answer) with the same answer on every post, or (model, [answer per post])."""
    models, answers = {}, {}
    for name, (model, answer) in sources.items():
        models[name] = model
        per_post = answer if len(answer) == N else [answer] * N
        answers[name] = dict(zip(POSTS, per_post))
    return Run(dict(POSTS), models, answers)


def now_and_then(words=GOOD):
    """Answers like `words` on every other post, and shares one tag with it on the rest."""
    return [words if i % 2 else [words[0], "x", "y"] for i in range(N)]


def almost(words, n):
    """`words` on every post but number n: so that two members are not word for word the same."""
    return [words if i != n else [words[0], f"u{n}"] for i in range(N)]


def honest(n):
    """An independent member: one tag in common with GOOD, two of its own."""
    return ["apples", f"u{n}", f"v{n}"]


def noisy(shift: int, words=GOOD):
    """A model that agrees with itself only now and then: one shared tag, two of its own."""
    return [[words[0], f"x{shift}q{i}", f"y{shift}q{i}"] for i in range(N)]
