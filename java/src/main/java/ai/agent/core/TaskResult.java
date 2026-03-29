package ai.agent.core;

import java.util.List;
import java.util.Map;

/** Result of running a task to completion. */
public record TaskResult(
    boolean success,
    String answer,
    int steps,
    double durationSec,
    String error,
    List<Map<String, Object>> actions
) {}
