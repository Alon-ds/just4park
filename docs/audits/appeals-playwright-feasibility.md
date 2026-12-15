# Appeals municipal Playwright feasibility

Date: 2026-12-08. No municipal site was accessed and no form was submitted.

The current architecture prepares a signed-in user's local autofill package and a local Playwright script fills either a demo form or authority profile. Server records pending user submission; user alone submits and provides a confirmation number. This is safer than remote automated submission.

The current official form URL/selectors, terms, CAPTCHA/identity steps, file attachment flow, timeout behavior, and current field requirements were not verified. No changed-selector, CAPTCHA, timeout, network interruption, file failure or duplicate prevention mocked form suite was executed. Keep authority automation gated to verified profiles; never bypass CAPTCHA or identity checks. Future cloud browser sessions require explicit isolation, short-lived sessions, no stored identity numbers, user-visible review, and a hard manual final-submit boundary.
