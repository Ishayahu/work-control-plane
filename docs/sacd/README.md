# Security–Accessibility Co-Design (SACD)

**Status:** living design guidelines, draft 0.1. Working title; not a standard or a claim of scientific novelty.

## Origin and purpose

During development of Work Control Plane (WCP), a personal AI and planning service, a recurring design problem emerged: how to combine strong security, user-controlled identity and broad client compatibility without sacrificing one for the other. These guidelines generalize the emerging design for public benefit. They will evolve with implementation, testing and criticism. WCP is a case study, not a certified implementation.

## Principles

1. **Strong defaults.** Use the strongest practical, verified security profile by default. No silent downgrade or automatic fallback to weaker authentication.
2. **Progressive enhancement.** Start with a functional semantic interface, then add presentation and interactivity. JavaScript, CSS and modern browser features should not be prerequisites for basic operations where technically feasible.
3. **Independent dimensions.** Transport security, authentication assurance, authorization, data classification, presentation, identity ownership, recovery and availability are distinct dimensions, not one linear scale. A text browser can be a high-assurance client.
4. **Shared application core.** Keep business rules, tenant isolation, billing and authorization in a common service layer. Web, terminal and optional legacy adapters must not bypass it.
5. **Explicit compatibility exceptions.** Each weaker access profile is independently disabled by default and explicitly enabled by an authorized user within system-wide safety limits. The user must understand confidentiality, integrity and impersonation risks. No weaker channel may enable itself or broaden its privileges.
6. **Containment.** Compromise of a weaker channel must not grant access to stronger channels, security settings, unrelated data, other tenants or infrastructure. Use independently scoped credentials, sessions and server-side authorization. User consent cannot waive third-party rights or system-wide safety constraints.
7. **User-controlled identity.** Prefer user-controlled cryptographic credentials where appropriate; distinguish identity ownership from service authorization. Define issuance, proof of possession, rotation, revocation, recovery and irreversible loss explicitly.
8. **Evidence over configuration.** Verify negotiated security properties and actual rejection behavior. Configuration directives alone are not proof. Test both positive and negative cases on representative clients and deployment environments.
9. **Incremental implementation.** Implement profiles in response to actual needs. Document speculative extensions without making them release blockers. Revisit assumptions as technology and threats evolve.

## Access profile model

An access profile describes verified transport properties, authentication assurance, credential scope, permitted operations and data classes. Presentation capability is negotiated separately and never confers privileges.

For each request, the service must verify identity, credential validity and revocation; determine actual channel properties from trusted server-side evidence; check that the profile is enabled; and enforce the intersection of account permissions, credential scope, resource classification, operation requirements and system policy. Missing or unverifiable security attributes fail closed. Do not trust client-supplied claims about channel strength. Apply the same policy to direct URLs, APIs, background actions and alternate adapters.

Profiles are partially ordered: different channels may offer incomparable properties. Avoid assuming that a single numeric security level captures all risks.

## Illustrative profiles

| Profile | Transport | Authentication | Intended scope |
|---|---|---|---|
| Strict web | TLS 1.3, hybrid key exchange, strong cipher | mTLS | Ordinary authorized operations |
| Compatibility A | TLS 1.3, classical key exchange | mTLS | Explicitly allowed operations |
| Compatibility B | TLS 1.2 | mTLS where supported | Explicitly allowed operations |
| Further legacy | Older TLS or alternative authentication | To be evaluated | Restricted, independently enabled |
| Cleartext HTTP | No confidentiality or integrity | Separate narrowly scoped credential | Explicitly classified low-risk read-only data |
| SSH | Independently assessed SSH algorithms | Bound SSH credential | Operations allowed by actual assurance |

These are candidates, not universal recommendations or implemented WCP features. Obsolete protocols may be unacceptable even with consent. HTTP credentials are replayable if intercepted; HTTP cannot guarantee authentic responses. Never send primary credentials, privileged sessions, secrets or sensitive third-party data over HTTP. Restrict legacy credentials to their own audience and scope, support revocation, prevent cross-profile session reuse and enforce read-only access server-side. Even schedules may expose sensitive location or third-party information. A user marking data noncritical is necessary but not always sufficient.

## Threat model and invariants

Consider passive interception, active network modification, credential theft, downgrade, cross-profile escalation, tenant escape, malicious input, compromised devices and server compromise. Strong transport does not repair compromised endpoints. Hybrid key exchange does not make classical certificate signatures post-quantum secure. A live compromised server may observe active plaintext and alter application behavior.

Invariants: weaker credentials cannot change security policy; no automatic downgrade; no privilege amplification through adapters; no access outside the authorized data subset; no security claim without evidence. Separate confidentiality and integrity requirements. Recovery must not silently bypass the intended identity assurance.

## WCP case study

WCP uses Bottle, Jinja2 and HTMX as its web stack. The design aims for ordinary HTML forms, optional CSS/HTMX/JavaScript enhancements and a shared core. A restricted SSH application interface is a future candidate, not a system shell. Target compatibility research includes Lynx, Siemens CX65 (direct HTTP browser capability unverified) and HP iPAQ hx2490. WAP gateways are outside the current target; an optional adapter may be considered if needed.

Current strict transport target: TLS 1.3, X25519MLKEM768, TLS_AES_256_GCM_SHA384 and user-owned CA/device credentials. Static mTLS browser access has been demonstrated, but CI found classical-only key exchange accepted in a shared Apache virtual-host configuration. Strict transport compliance is therefore not established. Production must retain external port 443 and independent domain policies. Legacy modes, SSH access, full application identity mapping and profile enforcement are not yet implemented or validated.

## Verification checklist

- Test each profile with representative clients and actual negotiated properties.
- Reject unauthorized downgrades, disabled profiles, invalid credentials and cross-profile session reuse.
- Test direct endpoints, cross-tenant access, data classification changes, revocation and concurrent requests.
- Assume a weak credential is stolen; verify its maximum effective permissions and inability to escalate.
- Test the baseline interface without CSS or JavaScript and verify functional equivalence where policy permits.
- Document residual risks, unsupported clients, deployment-specific limitations and evidence.

## Related work and open research

SACD synthesizes existing ideas rather than claiming their invention: progressive enhancement, graceful degradation, least privilege, secure defaults, attribute-based access control, assurance levels, zero trust and ports-and-adapters architecture. A systematic literature and implementation review remains open.

Starting references:
- [NIST SP 800-63-4, Digital Identity Guidelines](https://pages.nist.gov/800-63-4/)
- [NIST SP 800-162, Guide to Attribute Based Access Control](https://csrc.nist.gov/pubs/sp/800/162/upd2/final)
- [NIST SP 800-207, Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final)
- [OWASP Application Security Verification Standard](https://owasp.org/www-project-application-security-verification-standard/)
- [W3C Web Content Accessibility Guidelines](https://www.w3.org/TR/WCAG22/)

Accessibility here includes device and network compatibility; it does not replace disability accessibility requirements. No conformance certification is currently defined. Contributions, counterexamples and comparisons are welcome. Update these guidelines as WCP produces evidence, distinguishing proposals from verified behavior.
