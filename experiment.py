"""One-step cooperative bandit. Run with Python 3 and numpy."""
import numpy as np
from itertools import product

# Each agent sees both job values and its own identity.
values = np.array(list(product(range(1, 5), repeat=2)))
actions = np.array(list(product(range(2), repeat=2)))
reward = np.array([[sum(v[j] for j in set(a)) for a in actions] for v in values])
s = np.arange(len(values))
agents = np.arange(2)


def train(seed, weighted):
    rng = np.random.default_rng(seed)
    q = rng.normal(0, .1, (len(s), 2, 2))
    log_w = np.zeros((len(s), 2))
    bias = np.zeros(len(s))
    first = rng.normal(-1, .2, (len(s), 2, 8))
    last = rng.normal(-1, .2, (len(s), 8))
    b = rng.normal(0, .3, last.shape)
    for _ in range(500):
        if weighted == 2:
            selected = q[:, agents, actions]
            u, v = np.exp(first), np.exp(last)
            z = selected @ u + b[:, None]
            neg = np.minimum(z, 0)
            h = np.maximum(z, 0) + np.expm1(neg)
            err = ((h * v[:, None]).sum(2) + bias[:, None] - reward) / 4
            dz = err[:, :, None] * v[:, None] * np.exp(neg)
            dq = dz @ u.transpose(0, 2, 1)
            for i, j in actions:
                q[:, i, j] -= .05 * dq[:, actions[:, i] == j, i].sum(1)
            first -= .05 * u * (selected.transpose(0, 2, 1) @ dz)
            last -= .05 * v * (h * err[:, :, None]).sum(1)
            b -= .05 * dz.sum(1)
            bias -= .05 * err.sum(1)
            continue
        w = np.exp(log_w)
        selected = q[:, agents, actions]
        error = (selected * w[:, None]).sum(2) + bias[:, None] - reward
        grad = np.stack([error[:, actions[:, i] == j].mean(1)
                         for i in agents for j in agents], axis=1).reshape(q.shape)
        q -= .05 * grad * w[:, :, None]
        if weighted:
            log_w -= .05 * (error[:, :, None] * selected).mean(1) * w
            bias -= .05 * error.mean(1)
    return q


def evaluate(policy):
    score = reward[s, 2 * policy[:, 0] + policy[:, 1]]
    return score.mean(), (score == reward.max(1)).mean()


if __name__ == "__main__":
    print("mean return, optimal fraction")
    print("random", reward.mean(), (reward == reward.max(1, keepdims=True)).mean())
    print("greedy", evaluate(np.repeat(values.argmax(1)[:, None], 2, axis=1)))
    print("split", evaluate(np.tile([0, 1], (len(s), 1))))
    for weighted in (0, 1, 2):
        results = np.array([evaluate(train(seed, weighted).argmax(2)) for seed in range(20)])
        print(["VDN", "linear mixer", "ELU mixer"][weighted], results.mean(0), "std", results.std(0))
