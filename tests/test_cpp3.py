"""cpp@3: cpp@2 plus the rule declarator_lists (docs/cpp2/design.md)."""
import pytest

from cce_code_health.cpp_backend import analyze
from cce_code_health.cpp_kernels import code_tokens, declared, partners
from cce_code_health.profiles import get


# cpp@3 rule "declarator_lists": every name of a comma-separated declaration and the names of a
# structured binding are locals (peclet-health, 2026-12-22: `V3 pos = b.pos, vel = b.vel;` hid vel)

def _declared(src, lists=True):
    toks = code_tokens("{ " + src + " }")
    return declared(toks, 0, len(toks), partners(toks) if lists else None)


@pytest.mark.parametrize("src,names", [
    ("const V3 pos = b.pos, vel = b.vel, w = b.w;", {"pos", "vel", "w"}),
    ("int a, b(2), c{3}, d[4], e;", {"a", "b", "c", "d", "e"}),
    ("double *a, *b = p, &c = q;", {"a", "b", "c"}),
    ("double *a = p, *const b = q;", {"a", "b"}),
    ("Kokkos::View<double*> u, v;", {"u", "v"}),
    ("Kokkos::View<double*> u(\"u\", n), v(\"v\", n);", {"u", "v"}),
    ("for (int i = 0, n = f(x, y); i < n; ++i) g(i, n);", {"i", "n"}),
    ("int a = f(x, y), b = g<A, B, C>(z), c = h{p, q}.r;", {"a", "b", "c"}),
    ("int a = x < y, b = t ? x : y;", {"a", "b"}),
    ("auto [a, b] = f(); const auto& [c, d]{q}; for (auto&& [k, v] : m) g(k);", {"a", "b", "c", "d", "k", "v"}),
])
def test_declarator_lists_name_every_local(src, names):
    assert _declared(src) == names


@pytest.mark.parametrize("src", [
    "f(a * b, c); g(i > n, x); y = a * b;",         # arguments, not declarators
    "return a, b; delete p, q;",
    "x[i] = a, b = c;",
    "m = q[i], r = s;",
])
def test_expressions_with_commas_declare_nothing(src):
    assert _declared(src) == _declared(src, lists=False) == set()


@pytest.mark.parametrize("src,names", [
    ("void f(int a, Type, Other) { x(p, q); }", {"f", "a"}),      # unnamed parameters are types
    ("explicit S(int a) : x(a), y(a) { } int z;", {"S", "a", "z"}),   # member initialisers
    ("struct D : A, B { int q; };", {"D", "q"}),                    # bases
    ("explicit S(int n) : a_(n), b_(n) { } ~S() = default;", {"S", "n"}),
    ("explicit S(int n) : a_(n), b_(n) { } [[nodiscard]] int size();", {"S", "n", "size"}),
    ("constexpr bool ok = all_v<A, B, C>;", {"ok"}),
    ("auto t = mk<A, B, sizeof(T)>(n); auto u = mk<A, B, (N > 1)>(n);", {"t", "u"}),
    ("template <class T, class U> void g(T t, U u) const { } int k, l;", {"T", "g", "t", "u", "k", "l"}),
])
def test_other_comma_lists_are_not_declarators(src, names):
    assert _declared(src) == names


COMMAS = """\
void launch(Body b, int n) {
  const V3 pos = b.pos, vel = b.vel, angVel = b.angVel;
  Kokkos::parallel_for(n, KOKKOS_LAMBDA(const int i) {
    double r = 0, vel2 = 1;
    f(i) = pos + vel + angVel + r + vel2 + late;
  }), late = 1;
}
"""


def test_comma_declarators_are_captures_in_cpp3_only():
    split = COMMAS.replace(", vel = ", "; const V3 vel = ").replace(", angVel = ", "; const V3 angVel = ")
    caps = {(p, s): {f.name: f.captures for f in analyze("c.cpp", s, get(p)).functions}["launch::lambda#1"]
            for p in ("cpp@1", "cpp@2", "cpp@3") for s in (COMMAS, split)}
    assert caps["cpp@1", COMMAS] == caps["cpp@2", COMMAS] == 1    # frozen: only pos is seen
    assert caps["cpp@3", COMMAS] == caps["cpp@3", split] == caps["cpp@1", split] == 3


@pytest.mark.parametrize("typ", """const V3|auto|V3 const|unsigned int|long long|const long double|struct Foo
::ns::V3|MACRO const double|[[maybe_unused]] const double|alignas(16) double|decltype(b.pos)
std::decay_t<decltype(b.pos)>|Kokkos::View<double*>::HostMirror|typename View<T*>::value_type
std::vector<double>::iterator|Kokkos::Array<double, (N + 1)>|std::function<double(int)>
Kokkos::View<double*, Kokkos::MemoryTraits<Kokkos::Unmanaged>>""".replace("\n", "|").split("|"))
@pytest.mark.parametrize("ref", ["", "&", "*"])
@pytest.mark.parametrize("before", ["", "switch (n) { case 1: ", "switch (n) { case M::X: ", "switch (n) { default: "])
def test_captures_do_not_depend_on_how_locals_are_written(typ, ref, before):
    names = ("pos", "vel", "om")
    forms = [" ".join(f"{typ}{ref} {n} = b.{n};" for n in names),
             " ".join(f"{typ}{ref} {n}(b.{n});" for n in names),
             f"{typ} " + ", ".join(f"{ref}{n} = b.{n}" for n in names) + ";",
             f"{typ} " + ", ".join(f"{ref}{n}(b.{n})" for n in names) + ";"]
    for form in forms:
        assert set(names) <= _declared(before + form), form
