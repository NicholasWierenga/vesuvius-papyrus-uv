"""Two synthetic UV edits on one regular lattice. Standard library, no files."""
from fractions import Fraction as Q
from itertools import product

CENTER = (6, 6)


def distance(p):
    i, j = p[0] - CENTER[0], p[1] - CENTER[1]
    return max(abs(i), abs(j), abs(i+j))


def triangles(end, step):
    """Split each cell along the bottom-left to top-right diagonal."""
    marks = list(range(0, end, step)) + [end]
    for (l, r), (t, b) in product(zip(marks, marks[1:]), repeat=2):
        yield (l, b), (l, t), (r, t)
        yield (l, b), (r, t), (r, b)


def area(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def lift(end, step, samples):
    """Interpolate from the coarse nodes only, checking every shared edge."""
    out = {}
    for a, b, c in triangles(end, step):
        den = area(a, b, c)
        for p in product(range(a[0], c[0]+1), range(min(b[1], c[1]), a[1]+1)):
            weights = area(p,b,c), area(a,p,c), area(a,b,p)
            if min(weights) < 0:
                continue
            value = tuple(sum(Q(w, den)*samples[v][k] for w,v in zip(weights,(a,b,c)))
                          for k in (0,1))
            if out.setdefault(p, value) != value:
                raise ValueError("incident triangles disagree")
    if len(out) != (end+1)**2:
        raise ValueError("incomplete map")
    return out


def add(a, b):
    return a[0]+b[0], a[1]+b[1]


def subtract(a, b):
    return a[0]-b[0], a[1]-b[1]


def experiment(end=12):
    grid = list(product(range(end+1), repeat=2))
    original = {p:(4*p[0],4*p[1]) for p in grid}

    def seed(field, step):
        return {v:field[v] for face in triangles(end,step) for v in face}

    first = seed(original,3)
    assert lift(end,3,first) == original
    first[CENTER] = add(first[CENTER],(3,0))
    saved = lift(end,3,first)

    untouched = seed(saved,2)
    second = untouched.copy()
    second[CENTER] = add(second[CENTER],(0,1))
    absolute = lift(end,2,second)
    noop = lift(end,2,untouched)
    # Once a map already lies on a given mesh, a repeat pass on it is exact.
    assert lift(end,3,seed(saved,3)) == saved
    assert lift(end,2,seed(noop,2)) == noop
    delta = lift(end,2,{p:subtract(second[p],untouched[p]) for p in second})
    applied = {p:add(saved[p],delta[p]) for p in grid}
    # A known local change needs only the seven affected coordinates.
    direct = saved.copy()
    x, y = CENTER
    for p in product(range(x-1,x+2), range(y-1,y+2)):
        if distance(p) < 2:
            direct[p] = add(saved[p], (0, 1-Q(distance(p),2)))
    zero = lift(end,2,{p:subtract(untouched[p],untouched[p]) for p in untouched})
    assert all(add(saved[p],zero[p]) == saved[p] for p in grid)

    # Predictions are checked only after the three transfers.
    assert applied == direct
    for p in grid:
        d = distance(p)
        assert subtract(saved[p],original[p]) == (max(0,3-d),0)
        assert subtract(absolute[p],saved[p])[1] == max(0,1-Q(d,2))
        extra = subtract(absolute[p],direct[p])
        assert extra == subtract(noop[p],saved[p])
        assert extra == (Q(1,2) if d==3 else 0,0)
    for step, charts in [(3,[first]),(2,[untouched,second]),(1,[saved,noop,absolute,applied])]:
        for f in charts:
            assert all(area(f[a],f[b],f[c]) > 0 for a,b,c in triangles(end,step))
    return {p:(saved[p][0]-original[p][0],delta[p][1],absolute[p][0]-direct[p][0])
            for p in grid}


def main():
    if not __debug__:
        raise SystemExit("Use Python without optimization so all checks run.")
    data = experiment()
    short = experiment(10)
    assert all(short[p] == data[p] for p in short)
    print("d   sites   saved U   intended V   extra U")
    for d in range(5):
        ring = [row for p,row in data.items() if distance(p)==d]
        assert len(set(ring))==1
        u,v,e = ring[0]
        print(f"{d}   {len(ring):>5}   {str(u):>7}   {str(v):>10}   {str(e):>7}")
    rows = list(data.values())
    a,b,c = [sum(row[k]!=0 for row in rows) for k in range(3)]
    changed = sum(bool(v or e) for _,v,e in rows)
    print(f"First edit: {a}. Second edit: {b} direct or delta, {changed} absolute.")
    print(f"Extra U changes: {c}, also with no second edit. Total extra U: {sum(e for _,_,e in rows)}.")
    print("PASS  The same grid preserves its own interpolant. A zero change preserves the saved map.")
    print("PASS  Direct and lifted changes agree. Synthetic UV only.")


if __name__ == "__main__":
    main()
