"""Answer a question."""

from fundstelle.domain.answer import Answer


class AskService:
    """Placeholder with the final signature; the implementation follows."""

    def ask(
        self, question: str, *, topic: str | None = None, request_id: str | None = None
    ) -> Answer:
        """Answer with evidence, abstain or report an error (05, section 6).

        `topic` is the key of the life situation the question was asked from. Raises
        `InvalidQuestionError` for a question that is too short or too long and
        `UnknownTopicError` for an unknown key. Failures of the language model are not
        raised; they come back as an answer with the status `error` and the hits.
        """
        raise NotImplementedError
