# ADR 0020 · Make entity roles explicit in contracts

## Context

An operation’s contract tells callers what business action it performs, which entities participate, and what callers can rely on. Entities can share an identifier format or expose the same methods while carrying different business rules. When a callee has to infer the role from an identifier or an object’s shape, the signature hides a choice that affects behavior.

## Decision

Name each participating entity by its role in the operation. Make that role apparent at the call site through the name and type of the input. When one action involves several entities, define the role of each and validate the required relationships between them.

When the kind of entity changes the business action or its guarantees, give each action a dedicated contract. Select the action where the caller’s intent is known. Apply this rule to ports, use cases, adapter methods, and helpers. It applies equally when the distinction is encoded in a primitive identifier, an optional field, a flag, or a lookup. Share implementation once the action and participants are known. [Port contracts](0011-port-contracts.md)

Use polymorphism over a deliberately defined common role. Structural typing can establish that an implementation supplies the required operations. Each implementation must honor the same preconditions, effects, guarantees, and failure semantics. A new implementation can extend an existing role under those terms. Giving an existing input a second business meaning calls for a new contract.

## Rationale

- **One level of abstraction.** Choosing a business action and carrying it out are separate responsibilities. Making the choice explicit lets the callee focus on the action it names. [Clean Code, chapter 3](https://www.oreilly.com/library/view/clean-code-a/9780136083238/chapter03.xhtml)
- **Interface Segregation Principle.** Give callers the actions, inputs, and guarantees their use case requires. A single method can couple unrelated callers when it bundles independently used behaviors behind one argument. [Clean Architecture, chapter 10](https://www.oreilly.com/library/view/clean-architecture-a/9780134494272/ch10.xhtml)
- **Open–Closed Principle and Liskov Substitution Principle.** A stable behavioral contract gives new implementations a defined way to extend the system. Substitutability depends on the guarantees callers observe. Adding entity-specific branches to reinterpret existing inputs requires changing the operation each time another meaning is admitted. [Martin on the Open–Closed Principle](https://blog.cleancoder.com/uncle-bob/2014/05/12/TheOpenClosedPrinciple.html) · [Clean Architecture, chapter 9](https://www.oreilly.com/library/view/clean-architecture-a/9780134494272/ch9.xhtml)
- **Single Responsibility Principle and Common Closure Principle.** Group operations and rules that change for the same business reason. Give independently evolving policies dedicated paths. An operation that enforces a relationship between entities has a coherent reason to change when the rules for that relationship change. [Martin on Single Responsibility](https://blog.cleancoder.com/uncle-bob/2014/05/08/SingleReponsibilityPrinciple.html) · [Clean Architecture, chapter 13](https://www.oreilly.com/library/view/clean-architecture-a/9780134494272/ch13.xhtml)

## Verification

Trace each input from the caller to the point where its business role is established. Review generic IDs, unions, optional fields, flags, attribute checks, and lookup fallbacks for hidden choices among business actions. Exercise the required relationship when an operation takes multiple entities. Apply the same behavioral contract tests to implementations of a shared role.
