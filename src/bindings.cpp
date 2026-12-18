#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <meddly/meddly.h>
#include <meddly/initializer.h>
#include <meddly/io_dot.h>

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <limits>
#include <memory>
#include <optional>
#include <sstream>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace py = pybind11;
namespace md = MEDDLY;

namespace {

// MEDDLY uses process-wide state. All calls here retain the Python GIL.
struct Runtime {
    Runtime() {
        if (md::initializer_list::libraryIsRunning()) {
            throw std::runtime_error("MEDDLY is already initialized by another owner");
        }
        md::initialize();
    }
    ~Runtime() noexcept {
        try { md::cleanup(); } catch (...) {}
    }
    Runtime(const Runtime&) = delete;
    Runtime& operator=(const Runtime&) = delete;
};

std::shared_ptr<Runtime> acquire_runtime() {
    static std::weak_ptr<Runtime> current;
    auto runtime = current.lock();
    if (!runtime) {
        runtime = std::make_shared<Runtime>();
        current = runtime;
    }
    return runtime;
}

struct Domain {
    std::shared_ptr<Runtime> runtime;
    std::vector<int> bounds;
    md::domain* native = nullptr;

    explicit Domain(std::vector<int> b) : bounds(std::move(b)) {
        if (bounds.empty() || bounds.size() > static_cast<size_t>(std::numeric_limits<int>::max())) {
            throw py::value_error("bounds must contain at least one variable");
        }
        for (int bound : bounds) {
            if (bound <= 0) throw py::value_error("each bound must be positive");
        }
        runtime = acquire_runtime();
        native = md::domain::createBottomUp(bounds.data(), static_cast<unsigned>(bounds.size()));
        if (!native) throw std::runtime_error("MEDDLY failed to create the domain");
    }
    ~Domain() noexcept {
        if (native) {
            try { md::domain::destroy(native); } catch (...) {}
        }
    }
    Domain(const Domain&) = delete;
    Domain& operator=(const Domain&) = delete;
};

struct Edge;

enum class Storage { FULL, SPARSE, FULL_OR_SPARSE };
enum class MemoryManager { ORIGINAL_GRID, ARRAY_PLUS_GRID, MALLOC, HEAP };
// Only SIMPLE_STORAGE is defined by the supported MEDDLY release.
enum class NodeStorage { SIMPLE };

struct Policies {
    std::optional<Storage> storage;
    std::optional<md::reduction_rule> reduction;
    std::optional<md::policies::node_deletion> deletion;
    std::optional<md::policies::reordering_type> reorder;
    std::optional<md::policies::variable_swap_type> swap;
    std::optional<MemoryManager> memory_manager;
    std::optional<NodeStorage> node_storage;
    std::optional<bool> use_reference_counts;

    md::policies apply(bool relation) const {
        md::policies p(relation);
        auto valid = [](auto value, int last) { return int(value) >= 0 && int(value) <= last; };
        if ((storage && !valid(*storage, 2)) || (reduction && !valid(*reduction, 2)) ||
            (deletion && !valid(*deletion, 2)) || (reorder && !valid(*reorder, 7)) ||
            (swap && !valid(*swap, 1)) || (memory_manager && !valid(*memory_manager, 3)) ||
            (node_storage && !valid(*node_storage, 0)))
            throw py::value_error("invalid forest policy value");
        if (storage) {
            switch (*storage) {
                case Storage::FULL: p.setFullStorage(); break;
                case Storage::SPARSE: p.setSparseStorage(); break;
                case Storage::FULL_OR_SPARSE: p.setFullOrSparse(); break;
            }
        }
        if (reduction) {
            if (*reduction == md::reduction_rule::IDENTITY_REDUCED && !relation)
                throw py::value_error("identity reduction requires a relation forest");
            p.reduction = *reduction;
        }
        if (deletion) p.deletion = *deletion;
        if (reorder) p.reorder = *reorder;
        if (swap) p.swap = *swap;
        if (relation && p.swap == md::policies::variable_swap_type::LEVEL && p.reduction == md::reduction_rule::IDENTITY_REDUCED)
            throw py::value_error("level swaps do not support identity-reduced relations");
        if (use_reference_counts) p.useReferenceCounts = *use_reference_counts;
        if (memory_manager) {
            switch (*memory_manager) {
                case MemoryManager::ORIGINAL_GRID: p.nodemm = md::ORIGINAL_GRID; break;
                case MemoryManager::ARRAY_PLUS_GRID: p.nodemm = md::ARRAY_PLUS_GRID; break;
                case MemoryManager::MALLOC: p.nodemm = md::MALLOC_MANAGER; break;
                case MemoryManager::HEAP: p.nodemm = md::HEAP_MANAGER; break;
            }
        }
        if (node_storage) p.nodestor = md::SIMPLE_STORAGE;
        return p;
    }
};

struct Forest : std::enable_shared_from_this<Forest> {
    std::shared_ptr<Domain> domain;
    bool relation;
    md::range_type range;
    md::edge_labeling labeling;
    Policies policies;
    double terminal_precision;
    size_t reorder_generation = 0;
    md::forest* native = nullptr;

    Forest(std::shared_ptr<Domain> d, bool r, md::range_type t, md::edge_labeling l,
           std::shared_ptr<Policies> p = nullptr, std::optional<double> precision = std::nullopt)
        : domain(std::move(d)), relation(r), range(t), labeling(l), policies(p ? *p : Policies{}) {
        if (!domain) throw py::value_error("domain must not be None");
        if (int(t) < 0 || int(t) > 2 || int(l) < 0 || int(l) > 3)
            throw py::value_error("invalid range or labeling");
        if (precision && (!std::isfinite(*precision) || *precision < 0 ||
            (t != md::range_type::REAL && *precision != 0)))
            throw py::value_error("terminal_precision must be finite and nonnegative, and requires a real range");
        if (l == md::edge_labeling::INDEX_SET) {
            throw py::value_error("index-set forests are not exposed");
        }
        if (l == md::edge_labeling::EVPLUS && t != md::range_type::INTEGER) {
            throw py::value_error("EVPLUS requires an integer range");
        }
        if (l == md::edge_labeling::EVTIMES && (t != md::range_type::REAL || !r)) {
            throw py::value_error("EVTIMES requires a real relation forest");
        }
        native = md::forest::create(domain->native, relation, range, labeling, policies.apply(relation));
        if (!native) throw std::runtime_error("MEDDLY failed to create the forest");
        if (precision) native->setTerminalPrecision(*precision);
        terminal_precision = native->getTerminalPrecision();
    }
    ~Forest() noexcept {
        if (native) {
            try { md::forest::destroy(native); } catch (...) {}
        }
    }
    Forest(const Forest&) = delete;
    Forest& operator=(const Forest&) = delete;

    std::vector<int> variable_order() const {
        std::vector<int> order(domain->bounds.size() + 1);
        native->getVariableOrder(order.data());
        return std::vector<int>(order.begin() + 1, order.end());
    }

    void reorder_variables(const std::vector<int>& order) {
        if (labeling != md::edge_labeling::MULTI_TERMINAL) {
            PyErr_SetString(PyExc_NotImplementedError, "reordering is currently supported only for multi-terminal forests");
            throw py::error_already_set();
        }
        const auto n = domain->bounds.size();
        if (order.size() != n) throw py::value_error("order must contain each variable exactly once");
        std::vector<bool> seen(n + 1, false);
        for (int var : order) {
            if (var < 1 || static_cast<size_t>(var) > n || seen[var])
                throw py::value_error("order must contain each variable exactly once");
            seen[var] = true;
        }
        std::vector<int> native_order(1, 0);
        native_order.insert(native_order.end(), order.begin(), order.end());
        ++reorder_generation;
        native->reorderVariables(native_order.data());
    }

    void swap_variables(int level) {
        auto order = variable_order();
        if (level < 1 || static_cast<size_t>(level) >= order.size())
            throw py::value_error("level must identify two adjacent levels");
        std::swap(order[level - 1], order[level]);
        reorder_variables(order);
    }

    void require_default_order_for_archive() const {
        auto order = variable_order();
        for (size_t i = 0; i < order.size(); ++i)
            if (order[i] != static_cast<int>(i + 1))
                throw py::value_error("serialization requires the default variable order");
    }

    md::rangeval value(py::handle obj, bool default_one) const {
        if (obj.is_none()) {
            switch (range) {
                case md::range_type::BOOLEAN: return md::rangeval(default_one);
                case md::range_type::INTEGER: return md::rangeval(long(default_one));
                case md::range_type::REAL: return md::rangeval(double(default_one));
            }
        }
        switch (range) {
            case md::range_type::BOOLEAN:
                if (!py::isinstance<py::bool_>(obj)) throw py::type_error("boolean forest requires bool values");
                return md::rangeval(py::cast<bool>(obj));
            case md::range_type::INTEGER:
                if (labeling == md::edge_labeling::EVPLUS && py::isinstance<py::float_>(obj)) {
                    double v = py::cast<double>(obj);
                    if (v == std::numeric_limits<double>::infinity())
                        return md::rangeval(md::range_special::PLUS_INFINITY, range);
                }
                if (!py::isinstance<py::int_>(obj) || py::isinstance<py::bool_>(obj))
                    throw py::type_error("integer forest requires int values");
                return md::rangeval(py::cast<long>(obj));
            case md::range_type::REAL: {
                if ((!py::isinstance<py::float_>(obj) && !py::isinstance<py::int_>(obj))
                    || py::isinstance<py::bool_>(obj))
                    throw py::type_error("real forest requires int or float values");
                double v = py::cast<double>(obj);
                if (!std::isfinite(v) || std::abs(v) > std::numeric_limits<float>::max())
                    throw py::value_error("real value must be finite and fit in a float");
                return md::rangeval(v);
            }
        }
        throw std::runtime_error("unknown range type");
    }

    void set_assignment(md::minterm& m, const std::vector<int>& from,
                        py::handle to, bool pattern) const {
        const size_t n = domain->bounds.size();
        if (from.size() != n) throw py::value_error("assignment length must match the domain");
        std::vector<int> dest;
        if (relation) {
            if (to.is_none()) throw py::value_error("a relation requires a 'to' assignment");
            dest = py::cast<std::vector<int>>(to);
            if (dest.size() != n) throw py::value_error("'to' length must match the domain");
        } else if (!to.is_none()) {
            throw py::value_error("'to' is only valid for relation forests");
        }
        const auto order = variable_order();
        for (size_t i = 0; i < n; ++i) {
            int a = from[i], b = relation ? dest[i] : 0;
            const int bound = domain->bounds[i];
            if ((a < 0 && !(pattern && a == md::DONT_CARE)) || a >= bound)
                throw py::value_error("assignment value outside domain");
            if (relation && ((b < 0 && !(pattern && (b == md::DONT_CARE || b == md::DONT_CHANGE))) || b >= bound))
                throw py::value_error("'to' value outside domain");
            const auto pos = std::find(order.begin(), order.end(), static_cast<int>(i + 1));
            const unsigned level = static_cast<unsigned>(pos - order.begin() + 1);
            if (relation) m.setVars(level, a, b);
            else m.setVar(level, a);
        }
    }

    std::shared_ptr<Edge> constant(py::object v);
    std::shared_ptr<Edge> variable(int level, bool primed);
    std::shared_ptr<Edge> point(const std::vector<int>& from, py::object v,
                                py::object to, py::object def);
    void write_dot(const std::vector<std::shared_ptr<Edge>>& edges, const std::string& basename) const;
    py::dict ev_graph(const std::vector<std::shared_ptr<Edge>>& edges) const;
    py::dict inspect_graph(const std::vector<std::shared_ptr<Edge>>& edges, size_t max_nodes) const;
    py::bytes dumps(const std::vector<std::shared_ptr<Edge>>& edges) const;
    std::vector<std::shared_ptr<Edge>> loads(py::bytes data);
};

struct Edge {
    // Members are destroyed in reverse order, keeping the forest alive until
    // the native edge has detached.
    std::shared_ptr<Forest> forest;
    md::dd_edge native;
    explicit Edge(std::shared_ptr<Forest> f) : forest(std::move(f)), native(forest->native) {}
    Edge(const Edge&) = delete;
    Edge& operator=(const Edge&) = delete;

    py::object evaluate(const std::vector<int>& from, py::object to) const {
        md::minterm m(forest->native);
        forest->set_assignment(m, from, to, false);
        md::rangeval result;
        native.evaluate(m, result);
        if (result.isPlusInfinity()) return py::float_(std::numeric_limits<double>::infinity());
        switch (result.getType()) {
            case md::range_type::BOOLEAN: return py::bool_(static_cast<bool>(result));
            case md::range_type::INTEGER: return py::int_(static_cast<long>(result));
            case md::range_type::REAL: return py::float_(static_cast<double>(result));
        }
        throw std::runtime_error("unknown result type");
    }

    void require_same(const Edge& other) const {
        if (forest != other.forest) throw py::value_error("operands must belong to the same forest");
    }

    std::shared_ptr<Edge> binary(const Edge& other, const std::string& op) const {
        require_same(other);
        bool boolean = forest->range == md::range_type::BOOLEAN;
        if ((op == "union" || op == "intersection") && !boolean)
            throw py::type_error("set operations require a boolean forest");
        if ((op == "add" || op == "multiply" || op == "divide" || op == "minimum" || op == "maximum") && boolean)
            throw py::type_error("arithmetic requires a numeric forest");
        if (op == "modulo" && forest->range != md::range_type::INTEGER)
            throw py::type_error("modulo requires an integer forest");
        auto result = std::make_shared<Edge>(forest);
        if (op == "union") md::apply(md::UNION(), native, other.native, result->native);
        else if (op == "intersection") md::apply(md::INTERSECTION(), native, other.native, result->native);
        else if (op == "subtract") {
            if (boolean) md::apply(md::DIFFERENCE(), native, other.native, result->native);
            else md::apply(md::MINUS(), native, other.native, result->native);
        }
        else if (op == "add") md::apply(md::PLUS(), native, other.native, result->native);
        else if (op == "multiply") md::apply(md::MULTIPLY(), native, other.native, result->native);
        else if (op == "divide") md::apply(md::DIVIDE(), native, other.native, result->native);
        else if (op == "minimum") md::apply(md::MINIMUM(), native, other.native, result->native);
        else if (op == "maximum") md::apply(md::MAXIMUM(), native, other.native, result->native);
        else if (op == "modulo") md::apply(md::MODULO(), native, other.native, result->native);
        else throw std::runtime_error("unknown operation");
        return result;
    }

    std::shared_ptr<Edge> complement() const {
        if (forest->range != md::range_type::BOOLEAN)
            throw py::type_error("complement requires a boolean forest");
        auto result = std::make_shared<Edge>(forest);
        md::apply(md::COMPLEMENT(), native, result->native);
        return result;
    }

    double cardinality() const {
        double result = 0;
        md::apply(md::CARDINALITY, native, result);
        return result;
    }

    py::tuple value_range() const {
        if (forest->range == md::range_type::BOOLEAN || forest->labeling != md::edge_labeling::MULTI_TERMINAL)
            throw py::value_error("value range requires a numeric multi-terminal forest");
        if (forest->range == md::range_type::INTEGER) {
            long low = 0, high = 0;
            md::MIN_RANGE().apply(native, low);
            md::MAX_RANGE().apply(native, high);
            return py::make_tuple(low, high);
        }
        double low = 0, high = 0;
        md::MIN_RANGE().apply(native, low);
        md::MAX_RANGE().apply(native, high);
        return py::make_tuple(low, high);
    }

    py::object cardinality_exact() const {
#ifdef HAVE_LIBGMP
        struct BigInt {
            mpz_t value;
            BigInt() { mpz_init(value); }
            ~BigInt() { mpz_clear(value); }
        } result;
        md::apply(md::CARDINALITY, native, static_cast<mpz_ptr>(result.value));
        // Base 16 avoids Python's decimal string length limit.
        std::vector<char> digits(mpz_sizeinbase(result.value, 16) + 3);
        mpz_get_str(digits.data(), 16, result.value);
        char* end = nullptr;
        PyObject* number = PyLong_FromString(digits.data(), &end, 16);
        if (!number) throw py::error_already_set();
        return py::reinterpret_steal<py::object>(number);
#else
        PyErr_SetString(PyExc_NotImplementedError, "MEDDLY and bindings must be built with GMP for exact cardinality");
        throw py::error_already_set();
#endif
    }

    std::shared_ptr<Edge> copy_to(std::shared_ptr<Forest> target) const {
        if (!target) throw py::value_error("target forest must not be None");
        if (target->domain != forest->domain || target->relation != forest->relation ||
            target->range != forest->range)
            throw py::value_error("copy requires the same domain, relation kind and range");
        auto result = std::make_shared<Edge>(target);
        md::apply(md::COPY(), native, result->native);
        return result;
    }

    // MEDDLY interprets integer sets as distance functions. Negative MT
    // terminals denote unreachable states, while EV+ uses positive infinity.
    // The transition relation must be Boolean in all supported variants.
    std::shared_ptr<Edge> image(const Edge& relation, bool backward,
                                const std::string& algorithm) const {
        if (forest->relation || !relation.forest->relation ||
            forest->domain != relation.forest->domain ||
            relation.forest->range != md::range_type::BOOLEAN ||
            relation.forest->labeling != md::edge_labeling::MULTI_TERMINAL)
            throw py::value_error("requires a set and a Boolean multi-terminal relation on the same domain");
        const bool boolean = forest->range == md::range_type::BOOLEAN &&
            forest->labeling == md::edge_labeling::MULTI_TERMINAL;
        const bool distance = forest->range == md::range_type::INTEGER &&
            (forest->labeling == md::edge_labeling::MULTI_TERMINAL ||
             forest->labeling == md::edge_labeling::EVPLUS);
        if (!boolean && !distance)
            throw py::value_error("image and reachability require Boolean or integer distance sets");
        if (distance && forest->labeling == md::edge_labeling::MULTI_TERMINAL &&
            !forest->native->isFullyReduced())
            throw py::value_error("integer multi-terminal distance sets must be fully reduced");
        if (algorithm != "image" && algorithm != "traditional" && algorithm != "saturation")
            throw py::value_error("algorithm must be 'traditional' or 'saturation'");
        if (algorithm == "saturation" && distance && forest->labeling == md::edge_labeling::MULTI_TERMINAL) {
            PyErr_SetString(PyExc_NotImplementedError,
                "integer multi-terminal saturation is disabled due to upstream zero-distance defects; "
                "use traditional reachability");
            throw py::error_already_set();
        }
        auto result = std::make_shared<Edge>(forest);
        if (algorithm == "saturation") md::apply(md::REACHABLE_SATUR(!backward, 1), native, relation.native, result->native);
        else if (algorithm == "traditional") md::apply(md::REACHABLE_TRAD_NOFS(!backward), native, relation.native, result->native);
        else if (backward) md::apply(md::PRE_IMAGE(), native, relation.native, result->native);
        else md::apply(md::POST_IMAGE(), native, relation.native, result->native);
        return result;
    }

    std::shared_ptr<Edge> cross(const Edge& other, std::shared_ptr<Forest> target) const {
        if (!target) throw py::value_error("target forest must not be None");
        require_same(other);
        if (forest->relation || forest->range != md::range_type::BOOLEAN ||
            !target->relation || target->range != md::range_type::BOOLEAN ||
            forest->domain != target->domain)
            throw py::value_error("cross requires boolean sets and a boolean relation forest on the same domain");
        auto result = std::make_shared<Edge>(target);
        md::apply(md::CROSS(), native, other.native, result->native);
        return result;
    }

    std::shared_ptr<Edge> compare(const Edge& other, std::shared_ptr<Forest> target,
                                  const std::string& op) const {
        if (!target) throw py::value_error("target forest must not be None");
        require_same(other);
        if (forest->range == md::range_type::BOOLEAN || target->range != md::range_type::BOOLEAN ||
            target->domain != forest->domain || target->relation != forest->relation)
            throw py::value_error("comparison requires numeric operands and a matching boolean forest");
        auto result = std::make_shared<Edge>(target);
        if (op == "==") md::apply(md::EQUAL(), native, other.native, result->native);
        else if (op == "!=") md::apply(md::NOT_EQUAL(), native, other.native, result->native);
        else if (op == "<") md::apply(md::LESS_THAN(), native, other.native, result->native);
        else if (op == "<=") md::apply(md::LESS_THAN_EQUAL(), native, other.native, result->native);
        else if (op == ">") md::apply(md::GREATER_THAN(), native, other.native, result->native);
        else if (op == ">=") md::apply(md::GREATER_THAN_EQUAL(), native, other.native, result->native);
        else throw py::value_error("unknown comparison operator");
        return result;
    }
};

struct MintermIterator {
    std::shared_ptr<Edge> edge;
    size_t generation;
    md::dd_edge::iterator iterator;

    static md::dd_edge::iterator begin(const std::shared_ptr<Edge>& e) {
        return e->native.begin();
    }

    explicit MintermIterator(std::shared_ptr<Edge> e)
        : edge(std::move(e)), generation(edge->forest->reorder_generation), iterator(begin(edge)) {}

    py::tuple next() {
        if (generation != edge->forest->reorder_generation)
            throw std::runtime_error("forest variable order changed during iteration");
        if (!iterator) throw py::stop_iteration();
        const md::minterm& m = *iterator;
        const auto order = edge->forest->variable_order();
        std::vector<int> from(order.size()), to(order.size());
        for (size_t i = 0; i < from.size(); ++i) {
            const auto pos = std::find(order.begin(), order.end(), static_cast<int>(i + 1));
            unsigned level = static_cast<unsigned>(pos - order.begin() + 1);
            if (edge->forest->relation) m.getVars(level, from[i], to[i]);
            else from[i] = m.getVar(level);
        }
        const md::rangeval& value = m.getValue();
        py::object result;
        if (value.isPlusInfinity()) result = py::float_(std::numeric_limits<double>::infinity());
        else switch (value.getType()) {
            case md::range_type::BOOLEAN: result = py::bool_(static_cast<bool>(value)); break;
            case md::range_type::INTEGER: result = py::int_(static_cast<long>(value)); break;
            case md::range_type::REAL: result = py::float_(static_cast<double>(value)); break;
        }
        ++iterator;
        if (edge->forest->relation) return py::make_tuple(from, to, result);
        return py::make_tuple(from, result);
    }
};

std::shared_ptr<Edge> Forest::constant(py::object v) {
    auto result = std::make_shared<Edge>(shared_from_this());
    native->createConstant(value(v, false), result->native);
    return result;
}

std::shared_ptr<Edge> Forest::variable(int level, bool primed) {
    if (level < 1 || static_cast<size_t>(level) > domain->bounds.size())
        throw py::value_error("level must be between 1 and the number of variables");
    if (primed && !relation) throw py::value_error("primed variables require a relation forest");
    auto result = std::make_shared<Edge>(shared_from_this());
    native->createEdgeForVar(level, primed, result->native);
    return result;
}

std::shared_ptr<Edge> Forest::point(const std::vector<int>& from, py::object v,
                                    py::object to, py::object def) {
    md::minterm m(native);
    set_assignment(m, from, to, true);
    m.setValue(value(v, true));
    auto result = std::make_shared<Edge>(shared_from_this());
    m.buildFunction(value(def, false), result->native);
    return result;
}

namespace {
constexpr size_t max_archive_size = 256 * 1024 * 1024;

std::string archive_header(const Forest& f) {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s << "MEDDLY-PY/1 " << int(f.relation) << ' ' << int(f.range) << ' ' << int(f.labeling)
      << ' ' << std::setprecision(17) << f.terminal_precision;
    for (int bound : f.domain->bounds) s << ' ' << bound;
    s << '\n';
    return s.str();
}

std::string digest(const std::string& data) {
    return py::module_::import("hashlib").attr("sha256")(py::bytes(data))
        .attr("hexdigest")().cast<std::string>();
}

class ArchiveOutput : public md::ostream_output {
public:
    explicit ArchiveOutput(std::ostream& stream) : md::ostream_output(stream) {}
    void put(double value, int width = 0, int precision = 6, char format = 'g') override {
        md::ostream_output::put(value, width, std::max(precision, 17), format);
    }
};

class ArchiveInput : public md::istream_input {
    std::istream& stream;
public:
    explicit ArchiveInput(std::istream& s) : md::istream_input(s), stream(s) {}
    long get_integer() override {
        long n;
        if (!(stream >> n)) throw py::value_error("invalid integer in MEDDLY archive");
        return n;
    }
    double get_real() override {
        double n;
        if (!(stream >> n)) throw py::value_error("invalid real in MEDDLY archive");
        return n;
    }
};
} // namespace

namespace {
py::object ev_number(const md::edge_value& value) {
    switch (value.getType()) {
        case md::edge_type::INT: return py::int_(static_cast<int>(value));
        case md::edge_type::LONG: return py::int_(static_cast<long>(value));
        case md::edge_type::FLOAT: return py::float_(static_cast<float>(value));
        case md::edge_type::DOUBLE: return py::float_(static_cast<double>(value));
        default: throw std::runtime_error("unsupported MEDDLY edge value type");
    }
}
struct RecycleNode {
    void operator()(md::unpacked_node* p) const { if (p) md::unpacked_node::Recycle(p); }
};
}

py::dict Forest::inspect_graph(const std::vector<std::shared_ptr<Edge>>& edges, size_t max_nodes) const {
    if (edges.empty()) throw py::value_error("at least one edge is required");
    if (!max_nodes) throw py::value_error("max_nodes must be positive");
    const bool ev = labeling != md::edge_labeling::MULTI_TERMINAL;
    py::list roots, nodes;
    py::dict terminals;
    std::vector<md::node_handle> pending;
    std::set<md::node_handle> seen;
    auto add_terminal = [&](md::node_handle handle) {
        py::object v;
        if (ev) {
            if (handle != 0 && handle != -1) throw std::runtime_error("unknown edge-valued terminal");
            v = py::str(handle == 0 ? (labeling == md::edge_labeling::EVPLUS ? "infinity" : "zero") : "normal");
        } else {
            md::terminal t(native->getTerminalType(), handle);
            if (range == md::range_type::BOOLEAN) v = py::bool_(t.getBoolean());
            else if (range == md::range_type::INTEGER) v = py::int_(t.getInteger());
            else v = py::float_(t.getReal());
        }
        terminals[py::int_(handle)] = v;
    };
    for (const auto& edge : edges) {
        if (!edge || edge->forest.get() != this) throw py::value_error("all edges must belong to this forest");
        const auto h = edge->native.getNode();
        py::dict root;
        root["node"] = h;
        root["value"] = ev ? ev_number(edge->native.getEdgeValue()) : py::none();
        roots.append(root);
        if (h > 0) pending.push_back(h); else add_terminal(h);
    }
    while (!pending.empty()) {
        const auto h = pending.back(); pending.pop_back();
        if (!seen.insert(h).second) continue;
        if (seen.size() > max_nodes) throw py::value_error("diagram exceeds max_nodes");
        std::unique_ptr<md::unpacked_node, RecycleNode> node(md::unpacked_node::newFromNode(native, h, md::SPARSE_ONLY));
        py::dict item;
        item["node"] = h;
        item["level"] = native->getNodeLevel(h);
        py::list branches;
        for (unsigned i = 0; i < node->getSize(); ++i) {
            const auto child = node->down(i);
            py::dict branch;
            branch["index"] = node->index(i);
            branch["node"] = child;
            branch["value"] = ev ? ev_number(node->edgeval(i)) : py::none();
            branches.append(branch);
            if (child > 0) pending.push_back(child); else add_terminal(child);
        }
        item["branches"] = branches;
        nodes.append(item);
    }
    py::dict result;
    result["roots"] = roots;
    result["nodes"] = nodes;
    result["terminals"] = terminals;
    result["variable_order"] = variable_order();
    result["identity_reduced"] = relation && native->isIdentityReduced();
    return result;
}

py::dict Forest::ev_graph(const std::vector<std::shared_ptr<Edge>>& edges) const {
    if (labeling != md::edge_labeling::EVPLUS && labeling != md::edge_labeling::EVTIMES)
        throw py::value_error("edge-valued forest required");
    if (edges.empty()) throw py::value_error("at least one edge is required");
    py::list roots, nodes;
    std::vector<md::node_handle> pending;
    std::set<md::node_handle> seen;
    for (const auto& e : edges) {
        if (!e || e->forest.get() != this) throw py::value_error("all edges must belong to this forest");
        py::dict root;
        root["node"] = e->native.getNode();
        root["value"] = ev_number(e->native.getEdgeValue());
        roots.append(root);
        if (e->native.getNode() > 0) pending.push_back(e->native.getNode());
    }
    while (!pending.empty()) {
        const md::node_handle handle = pending.back();
        pending.pop_back();
        if (!seen.insert(handle).second) continue;
        std::unique_ptr<md::unpacked_node, RecycleNode> node(
            md::unpacked_node::newFromNode(native, handle, md::SPARSE_ONLY));
        py::dict item;
        item["node"] = handle;
        item["level"] = native->getNodeLevel(handle);
        py::list branches;
        for (unsigned i = 0; i < node->getSize(); ++i) {
            const md::node_handle child = node->down(i);
            py::dict branch;
            branch["index"] = node->index(i);
            branch["node"] = child;
            branch["value"] = ev_number(node->edgeval(i));
            branches.append(branch);
            if (child > 0) pending.push_back(child);
        }
        item["branches"] = branches;
        nodes.append(item);
    }
    py::dict result;
    result["roots"] = roots;
    result["nodes"] = nodes;
    result["identity_reduced"] = relation && native->isIdentityReduced();
    return result;
}

void Forest::write_dot(const std::vector<std::shared_ptr<Edge>>& edges,
                       const std::string& basename) const {
    if (labeling != md::edge_labeling::MULTI_TERMINAL)
        throw py::value_error("DOT export supports only multi-terminal forests: MEDDLY does not label edge values");
    if (edges.empty()) throw py::value_error("at least one edge is required");
    for (const auto& edge : edges)
        if (!edge || edge->forest.get() != this)
            throw py::value_error("all edges must belong to this forest");
    md::dot_maker dot(native, basename.c_str());
    for (size_t i = 0; i < edges.size(); ++i) {
        md::dd_edge root(edges[i]->native);
        const std::string label = "edge " + std::to_string(i);
        root.setLabel(label.c_str());
        dot.addRootEdge(root);
    }
    dot.doneGraph();
}

py::bytes Forest::dumps(const std::vector<std::shared_ptr<Edge>>& edges) const {
    require_default_order_for_archive();
    for (const auto& e : edges)
        if (!e || e->forest.get() != this) throw py::value_error("all edges must belong to this forest");
    std::ostringstream stream;
    stream.imbue(std::locale::classic());
    ArchiveOutput out(stream);
    {
        md::mdd_writer writer(out, native);
        for (const auto& e : edges) writer.writeRootEdge(e->native);
        writer.finish();
    }
    std::string payload = stream.str();
    const std::string header = archive_header(*this);
    if (payload.size() + header.size() + 65 > max_archive_size)
        throw py::value_error("MEDDLY archive exceeds 256 MiB");
    std::string hash = digest(header + payload);
    return py::bytes(header + hash + '\n' + payload);
}

std::vector<std::shared_ptr<Edge>> Forest::loads(py::bytes data) {
    require_default_order_for_archive();
    if (py::len(data) > max_archive_size) throw py::value_error("MEDDLY archive exceeds 256 MiB");
    std::string archive = data;
    const std::string header = archive_header(*this);
    if (archive.compare(0, header.size(), header) != 0 || archive.size() < header.size() + 65 ||
        archive[header.size() + 64] != '\n')
        throw py::value_error("incompatible or invalid MEDDLY archive header");
    const std::string payload = archive.substr(header.size() + 65);
    if (archive.substr(header.size(), 64) != digest(header + payload))
        throw py::value_error("MEDDLY archive checksum mismatch");
    // Parse into a temporary forest so a failed read cannot change this forest.
    // MEDDLY's parser assumes trusted input. A checksum detects accidental corruption only.
    std::istringstream stream(payload);
    stream.imbue(std::locale::classic());
    std::string code;
    long nodes;
    if (!(stream >> code >> nodes) || code.size() != 7 || nodes < 0 ||
        static_cast<size_t>(nodes) > payload.size())
        throw py::value_error("invalid MEDDLY archive node count");
    stream.clear();
    stream.seekg(0);
    auto temporary = std::make_shared<Forest>(domain, relation, range, labeling,
                                               std::make_shared<Policies>(policies), terminal_precision);
    ArchiveInput in(stream);
    md::mdd_reader reader(in, temporary->native);
    std::vector<std::shared_ptr<Edge>> edges;
    edges.reserve(reader.numRoots());
    for (unsigned i = 0; i < reader.numRoots(); ++i) {
        auto source = std::make_shared<Edge>(temporary);
        reader.readRootEdge(source->native);
        edges.push_back(source->copy_to(shared_from_this()));
    }
    return edges;
}

} // namespace

PYBIND11_MODULE(_native, m) {
    m.doc() = "Native MEDDLY decision diagram bindings";
    py::register_local_exception_translator([](std::exception_ptr p) {
        try { if (p) std::rethrow_exception(p); }
        catch (const md::error& e) {
            PyErr_SetString(e.getCode() == md::error::DIVIDE_BY_ZERO
                ? PyExc_ZeroDivisionError : PyExc_RuntimeError, e.getName());
        }
    });
    m.attr("DONT_CARE") = md::DONT_CARE;
    m.attr("DONT_CHANGE") = md::DONT_CHANGE;
#ifdef HAVE_LIBGMP
    m.attr("HAS_EXACT_CARDINALITY") = true;
#else
    m.attr("HAS_EXACT_CARDINALITY") = false;
#endif
    py::enum_<Storage>(m, "Storage")
        .value("FULL", Storage::FULL).value("SPARSE", Storage::SPARSE)
        .value("FULL_OR_SPARSE", Storage::FULL_OR_SPARSE);
    py::enum_<md::reduction_rule>(m, "Reduction")
        .value("FULLY_REDUCED", md::reduction_rule::FULLY_REDUCED)
        .value("QUASI_REDUCED", md::reduction_rule::QUASI_REDUCED)
        .value("IDENTITY_REDUCED", md::reduction_rule::IDENTITY_REDUCED);
    using Deletion = md::policies::node_deletion;
    py::enum_<Deletion>(m, "Deletion")
        .value("NEVER", Deletion::NEVER).value("OPTIMISTIC", Deletion::OPTIMISTIC)
        .value("PESSIMISTIC", Deletion::PESSIMISTIC);
    using Reordering = md::policies::reordering_type;
    py::enum_<Reordering>(m, "Reordering")
        .value("LOWEST_INVERSION", Reordering::LOWEST_INVERSION)
        .value("HIGHEST_INVERSION", Reordering::HIGHEST_INVERSION)
        .value("SINK_DOWN", Reordering::SINK_DOWN).value("BRING_UP", Reordering::BRING_UP)
        .value("LOWEST_COST", Reordering::LOWEST_COST).value("LOWEST_MEMORY", Reordering::LOWEST_MEMORY)
        .value("RANDOM", Reordering::RANDOM).value("LARC", Reordering::LARC);
    using Swap = md::policies::variable_swap_type;
    py::enum_<Swap>(m, "Swap").value("VAR", Swap::VAR).value("LEVEL", Swap::LEVEL);
    py::enum_<MemoryManager>(m, "MemoryManager")
        .value("ORIGINAL_GRID", MemoryManager::ORIGINAL_GRID)
        .value("ARRAY_PLUS_GRID", MemoryManager::ARRAY_PLUS_GRID)
        .value("MALLOC", MemoryManager::MALLOC).value("HEAP", MemoryManager::HEAP);
    py::enum_<NodeStorage>(m, "NodeStorage")
        .value("SIMPLE", NodeStorage::SIMPLE);
    py::class_<Policies, std::shared_ptr<Policies>>(m, "Policies")
        .def(py::init([](std::optional<Storage> storage, std::optional<md::reduction_rule> reduction,
                         std::optional<Deletion> deletion, std::optional<Reordering> reorder,
                         std::optional<Swap> swap, std::optional<MemoryManager> memory_manager,
                         std::optional<NodeStorage> node_storage, std::optional<bool> use_reference_counts) {
            return Policies{storage, reduction, deletion, reorder, swap, memory_manager, node_storage, use_reference_counts};
        }), py::kw_only(), py::arg("storage") = py::none(), py::arg("reduction") = py::none(),
            py::arg("deletion") = py::none(), py::arg("reorder") = py::none(),
            py::arg("swap") = py::none(), py::arg("memory_manager") = py::none(),
            py::arg("node_storage") = py::none(), py::arg("use_reference_counts") = py::none())
        .def_readwrite("storage", &Policies::storage).def_readwrite("reduction", &Policies::reduction)
        .def_readwrite("deletion", &Policies::deletion).def_readwrite("reorder", &Policies::reorder)
        .def_readwrite("swap", &Policies::swap).def_readwrite("memory_manager", &Policies::memory_manager)
        .def_readwrite("node_storage", &Policies::node_storage)
        .def_readwrite("use_reference_counts", &Policies::use_reference_counts);
    py::enum_<md::range_type>(m, "Range")
        .value("BOOL", md::range_type::BOOLEAN)
        .value("INT", md::range_type::INTEGER)
        .value("REAL", md::range_type::REAL);
    py::enum_<md::edge_labeling>(m, "Labeling")
        .value("MULTI_TERMINAL", md::edge_labeling::MULTI_TERMINAL)
        .value("EVPLUS", md::edge_labeling::EVPLUS)
        .value("EVTIMES", md::edge_labeling::EVTIMES);
    py::class_<MintermIterator>(m, "_MintermIterator")
        .def("__iter__", [](MintermIterator& it) -> MintermIterator& { return it; }, py::return_value_policy::reference_internal)
        .def("__next__", &MintermIterator::next);
    py::class_<Domain, std::shared_ptr<Domain>>(m, "Domain")
        .def(py::init<std::vector<int>>(), py::arg("bounds"))
        .def_property_readonly("bounds", [](const Domain& d) { return d.bounds; });
    py::class_<Forest, std::shared_ptr<Forest>>(m, "Forest")
        .def(py::init<std::shared_ptr<Domain>, bool, md::range_type, md::edge_labeling, std::shared_ptr<Policies>, std::optional<double>>(),
             py::arg("domain"), py::kw_only(), py::arg("relation") = false,
             py::arg("range") = md::range_type::BOOLEAN,
             py::arg("labeling") = md::edge_labeling::MULTI_TERMINAL, py::arg("policies") = py::none(),
             py::arg("terminal_precision") = py::none())
        .def_property_readonly("domain", [](const Forest& f) { return f.domain; })
        .def_readonly("relation", &Forest::relation)
        .def_readonly("range", &Forest::range)
        .def_readonly("labeling", &Forest::labeling)
        .def_readonly("terminal_precision", &Forest::terminal_precision)
        .def_property_readonly("variable_order", &Forest::variable_order)
        .def("reorder_variables", &Forest::reorder_variables, py::arg("order"))
        .def("swap_adjacent_variables", &Forest::swap_variables, py::arg("level"))
        .def("_write_dot", &Forest::write_dot, py::arg("edges"), py::arg("basename"))
        .def("_ev_graph", &Forest::ev_graph, py::arg("edges"))
        .def("inspect_graph", &Forest::inspect_graph, py::arg("edges"), py::kw_only(), py::arg("max_nodes") = 1000)
        .def("dumps", &Forest::dumps, py::arg("edges"))
        .def("loads", &Forest::loads, py::arg("data"))
        .def("constant", &Forest::constant, py::arg("value"))
        .def("variable", &Forest::variable, py::arg("level"), py::arg("primed") = false)
        .def("point", &Forest::point, py::arg("assignment"), py::arg("value") = py::none(),
             py::kw_only(), py::arg("to") = py::none(), py::arg("default") = py::none());
    py::class_<Edge, std::shared_ptr<Edge>>(m, "Edge")
        .def_property_readonly("forest", [](const Edge& e) { return e.forest; })
        .def_property_readonly("node_count", [](const Edge& e) { return e.native.getNodeCount(); })
        .def("evaluate", &Edge::evaluate, py::arg("assignment"), py::kw_only(), py::arg("to") = py::none())
        .def("iter_minterms", [](const std::shared_ptr<Edge>& e) { return std::make_unique<MintermIterator>(e); })
        .def("cardinality", &Edge::cardinality)
        .def("value_range", &Edge::value_range)
        .def("minimum", [](const Edge& a, const Edge& b) { return a.binary(b, "minimum"); }, py::arg("other"))
        .def("maximum", [](const Edge& a, const Edge& b) { return a.binary(b, "maximum"); }, py::arg("other"))
        .def("cardinality_exact", &Edge::cardinality_exact)
        .def("dumps", [](const std::shared_ptr<Edge>& e) { return e->forest->dumps({e}); })
        .def("equals", [](const Edge& e, const Edge& other) {
            return e.forest == other.forest && e.native == other.native;
        }, py::arg("other"))
        .def("copy_to", &Edge::copy_to, py::arg("forest"))
        .def("image", [](const Edge& e, const Edge& r, bool backward) { return e.image(r, backward, "image"); },
             py::arg("relation"), py::kw_only(), py::arg("backward") = false)
        .def("reachable", [](const Edge& e, const Edge& r, bool backward, const std::string& algorithm) {
            if (algorithm != "traditional" && algorithm != "saturation")
                throw py::value_error("algorithm must be 'traditional' or 'saturation'");
            return e.image(r, backward, algorithm);
        }, py::arg("relation"), py::kw_only(), py::arg("backward") = false, py::arg("algorithm") = "traditional")
        .def("saturate", [](const Edge& e, const Edge& r, bool backward) { return e.image(r, backward, "saturation"); },
             py::arg("relation"), py::kw_only(), py::arg("backward") = false)
        .def("cross", &Edge::cross, py::arg("other"), py::arg("forest"))
        .def("compare", &Edge::compare, py::arg("other"), py::arg("forest"), py::arg("op"))
        .def("__or__", [](const Edge& a, const Edge& b) { return a.binary(b, "union"); }, py::is_operator())
        .def("__and__", [](const Edge& a, const Edge& b) { return a.binary(b, "intersection"); }, py::is_operator())
        .def("__invert__", &Edge::complement, py::is_operator())
        .def("__add__", [](const Edge& a, const Edge& b) { return a.binary(b, "add"); }, py::is_operator())
        .def("__sub__", [](const Edge& a, const Edge& b) { return a.binary(b, "subtract"); }, py::is_operator())
        .def("__mul__", [](const Edge& a, const Edge& b) { return a.binary(b, "multiply"); }, py::is_operator())
        .def("__mod__", [](const Edge& a, const Edge& b) { return a.binary(b, "modulo"); }, py::is_operator())
        .def("__truediv__", [](const Edge& a, const Edge& b) { return a.binary(b, "divide"); }, py::is_operator());
    m.def("library_info", [](int what) -> py::object {
        const char* info = md::getLibraryInfo(what);
        return info ? py::cast(std::string(info)) : py::none();
    }, py::arg("what") = 0);
}
