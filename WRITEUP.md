# WRITEUP

### Understanding the real problem

I understood the main objective as reducing Sara’s repetitive daily workload through AI-assisted automation. Rather than simply integrating an LLM, I wanted to save her time, improve operational efficiency, identify urgent customer issues, and provide reliable information for decision-making.

### Assumptions

I assumed that classification did not need to rely entirely on AI. I chose a hybrid approach: deterministic rules for clear cases and LLM classification for ambiguous messages. Business logic, particularly SLA calculations, remains deterministic. I also distinguished message severity from SLA-based urgency.

### What was wrong and how I found it

I reviewed the existing code, examined CSV data, reproduced failures with targeted examples, and compared outputs under identical conditions.

- **SLA:** Compose incorrectly used 24 hours, while calendar calculations ignored Tehran holidays and local weekdays. Fixed-time comparisons and boundary tests exposed these issues.
- **Data ingestion:** Jalali timestamps, invalid reply times, duplicate identifiers, and multilingual order numbers were mishandled. Comparing CSV records with CLI output revealed these defects. The fixes recovered 35 dropped records and increased extracted order references from 334 to 438.
- **Dashboard:** Single-category uploads crashed, urgency was incorrectly calculated and sorted, and live updates were missing. These issues were reproduced through browser testing and simulated time.
- **AI integration:** Model severity was discarded, provider failures could interrupt analysis, and drafts were unnecessarily generated during upload. Mock responses and failure scenarios exposed these problems.
- **Deployment:** Clean Linux builds and backend container replacement revealed Rollup dependency and Nginx routing issues.

### What I cut and why

I removed the configurable SLA override, automatic draft generation during upload, message-ID-only draft caching, and raw HTML rendering of customer messages. These changes reduced unnecessary model calls, prevented stale responses, enforced business requirements, and improved security. I also avoided introducing unnecessary architectural complexity.

### Where AI misled me

During AI-assisted refactoring, the original manual reference-time control was unintentionally removed. Manual testing revealed the regression, and I restored it through Historical mode. AI-assisted rule improvements also performed well on development examples but generalised poorly to separate validation data. These experiences reinforced the importance of independent testing rather than trusting AI-generated implementation reports.

### Is classification good enough?

The revised rule-based fallback achieved 97.9% accuracy on 48 development examples, but only 65.6% on 32 separate validation examples. Validation high-severity recall was 66.7%, and urgency recall was 50%.

Although the hybrid pipeline and failure handling were tested, live LLM classification quality was not measured. I therefore cannot claim that classification is production-ready. A larger, independently labelled dataset and live LLM evaluation are necessary before relying on it for critical decisions.

### Safety of AI-generated replies

Customer messages are treated as untrusted input. Instead of generating unrestricted replies, the LLM selects a structured response plan, which the backend validates and converts into reviewed phrases. This limits fabricated claims, prompt injection, and unauthorised financial or timing promises.

Mock tests covered malicious instructions, prohibited promises, malformed responses, and provider failures. Three live synthetic drafts succeeded across Persian, English, and Finglish. Sara retains control by reviewing and editing drafts before use.

The final implementation passed 121 backend and 24 frontend tests, alongside production build and browser integration checks. The original CLI contract and historical-time functionality were preserved.