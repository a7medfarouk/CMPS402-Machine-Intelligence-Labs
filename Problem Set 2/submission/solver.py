"""Implement the generic CSP algorithms, without inspecting timetable records."""

from collections import deque
from typing import Dict, List, Set, Tuple

from scheduler.contracts import BinaryConstraint, Problem, UnaryConstraint

# scheduler/contracts.py supplies Problem.variables, .domains and .constraints.
# problem.is_complete(assignment) checks for all variables; it does NOT check validity.
# problem.satisfies_constraints(assignment) expects a complete assignment.
# A unary condition takes one value. A binary condition takes two in
# constraint.variables order; constraint.is_satisfied({name: value, ...}) handles that order.
# constraint.get_other(variable) returns the other endpoint; call it only on an endpoint.
#
# In MRV, LCV and forward checking, domains holds only UNASSIGNED variables.
# A missing key means assigned. A present key with set() means unassigned with no choices.


def one_consistency(problem: Problem) -> bool:
    """Filter unary domains, remove unary constraints and return whether all domains survive."""
    retained_constraints: List = []
    for constraint in problem.constraints:
        if isinstance(constraint, BinaryConstraint):
            retained_constraints.append(constraint)
        elif isinstance(constraint, UnaryConstraint):
            domain = problem.domains[constraint.variable]
            for value in domain.copy():
                if not constraint.is_satisfied({constraint.variable: value}):
                    domain.remove(value)
    problem.constraints = retained_constraints     
    return all(problem.domains[variable] for variable in problem.variables)

def minimum_remaining_values(problem: Problem, domains: Dict[str, Set]) -> str:
    """Choose the smallest current domain, including size zero; use declared order for ties."""
    for variable in problem.variables:
        if variable not in domains:
            continue
        else:
            min_domain_variable: str = variable
            break
    for variable in problem.variables:
        if variable not in domains:
            continue     
        if len(domains[variable]) < len(domains[min_domain_variable]):
            min_domain_variable = variable
    return min_domain_variable


def least_constraining_values(problem: Problem, variable: str, domains: Dict[str, Set]) -> List:
    """Order values by distinct neighbor values removed; break ties by ascending value."""
    # LCV only scores the choices; it must not change the supplied domains.
    lcv_order: list[tuple[str, int]] = []
    for value in domains[variable]:
        order: int = 0
        for constraint in problem.constraints:
            if isinstance(constraint, BinaryConstraint) and variable in constraint.variables:
                neighbor: str = constraint.get_other(variable)
                if neighbor in domains:
                    for neighbor_value in domains[neighbor]:
                        valid: bool = True
                        for constr in problem.constraints:
                            if isinstance(constr, BinaryConstraint) and variable in constr.variables and neighbor in constr.variables:
                                if not constr.is_satisfied({variable: value, neighbor: neighbor_value}):
                                    valid = False
                                    break
                        if valid:
                            order += 1
        lcv_order.append((value, order))
    lcv_order.sort(key= lambda pair: (-pair[1],pair[0]))           
    return [value for value,_ in lcv_order]


def forward_checking(problem: Problem, assigned_variable: str, assigned_value: str, domains: Dict[str, Set]) -> bool:
    """Filter all direct unassigned neighbors and report whether domains survive."""
    # assigned_variable has already been removed from domains. Apply all relevant
    # predicates for each neighbor. Keep size-zero entries; do not propagate from neighbors.
    for constraint in problem.constraints:
        if isinstance(constraint, BinaryConstraint) and assigned_variable in constraint.variables:
            neighbor: str = constraint.get_other(assigned_variable)
            if neighbor in domains:
                for neighbor_value in domains[neighbor].copy():
                    if not constraint.is_satisfied({assigned_variable: assigned_value, neighbor: neighbor_value}):
                        domains[neighbor].remove(neighbor_value)             
    return all(domains[variable] for variable in domains)


def solve_recursively(problem: Problem, assignment: dict[str, str], domains: Dict[str, Set]):
    if problem.is_complete(assignment):
        if problem.satisfies_constraints(assignment):
            return assignment
    variable = minimum_remaining_values(problem, domains)
    values = least_constraining_values(problem, variable, domains)
    for value in values:
        new_assignment = assignment.copy()
        new_domains = {variable: domain.copy() for variable, domain in domains.items()}
        new_assignment[variable] = value
        new_domains.pop(variable, None)
        if not forward_checking(problem, variable, value, new_domains):
            continue
        else:
            result = solve_recursively(problem, new_assignment, new_domains)
        if result is not None:
            return result
    return None  
    

def solve(problem: Problem) -> Dict[str, str] | None:
    """Use the four helpers; return a valid complete assignment or None."""
    # Before forward checking, add the value to the branch assignment and remove
    # that variable from the branch domains. Failed branches must not affect siblings.
    # {} is a valid solution to a problem with no variables, not a failure signal.
    if len(problem.variables) == 0:
        return {}
    if not one_consistency(problem):
        return None
                    
    assignment: dict[str, str] = {}    
    domains = {variable: domain.copy() for variable, domain in problem.domains.items()}      
    return solve_recursively(problem, assignment, domains)

def _revise(problem: Problem, constraints_between: List, xi: str, xj: str) -> bool:
    """Remove values from D_i that have no supporting value in D_j."""
    revised = False
    for x in problem.domains[xi].copy():
        has_support = False
        for y in problem.domains[xj]:
            # y supports x only if ALL constraints on this pair hold together
            if all(c.is_satisfied({xi: x, xj: y}) for c in constraints_between):
                has_support = True
                break
        if not has_support:
            problem.domains[xi].remove(x)
            revised = True
    return revised


def arc_consistency(problem):
    """Run AC-3 on a binary CSP after unary filtering and report whether all domains survive."""
    # Group the binary constraints by (unordered) pair of endpoints, and
    # build the neighbor sets.
    pair_constraints: Dict[frozenset, List] = {}
    neighbors: Dict[str, Set[str]] = {variable: set() for variable in problem.variables}
    for constraint in problem.constraints:
        if isinstance(constraint, BinaryConstraint):
            a, b = constraint.variables
            pair_constraints.setdefault(frozenset((a, b)), []).append(constraint)
            neighbors[a].add(b)
            neighbors[b].add(a)

    # An already-empty domain means failure.
    if not all(problem.domains[variable] for variable in problem.variables):
        return False

    # queue <- all the arcs in csp (two directed arcs per constrained pair)
    queue = deque()
    for xi in problem.variables:
        for xj in problem.variables:
            if xj in neighbors[xi]:
                queue.append((xi, xj))

    while queue:
        xi, xj = queue.popleft()                       # REMOVE-FIRST
        if _revise(problem, pair_constraints[frozenset((xi, xj))], xi, xj):
            if len(problem.domains[xi]) == 0:
                return False
            for xk in neighbors[xi] - {xj}:
                queue.append((xk, xi))
    return True
