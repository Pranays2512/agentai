package ai.agent.core;

/** Structured action plan returned by the LLM. */
public record PlanAction(
    String actionType,
    String description,
    String target,
    String value,
    String answer,
    String modelUsed
) {}
