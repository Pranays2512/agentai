package ai.agent.core;

/** Result of executing a single action. */
public record ActionResult(
    boolean success,
    String output,
    String error
) {}
