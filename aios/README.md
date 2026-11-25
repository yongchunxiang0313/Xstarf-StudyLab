# aios/ — optional Agent OS integration boundary (reserved)

StudyLab must work completely without AIOS. Nothing in `apps/`, `api/`, or `services/` imports
from this directory.

If integration is added later, it belongs here as an adapter that calls StudyLab's public
`/api` contracts (or a service port such as `services/generation`'s model-provider interface)
with a scoped user credential. It must not access the StudyLab database or storage directly,
and StudyLab does not implement an Agent OS of its own.
