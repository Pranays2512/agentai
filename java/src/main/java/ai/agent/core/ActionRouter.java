package ai.agent.core;

import ai.agent.ipc.PythonBridge;
import ai.agent.ipc.CppBridge;
import java.util.Set;

/**
 * ActionRouter — routes browser actions to Python, OS actions to C++.
 * No external dependencies.
 */
public class ActionRouter {

    private final PythonBridge python;
    private final CppBridge    cpp;

    private static final Set<String> CPP_ACTIONS = Set.of(
        "OS_CMD", "MOUSE_CLICK", "KEY_PRESS", "WINDOW_FOCUS", "SCREENSHOT"
    );

    public ActionRouter(PythonBridge python, CppBridge cpp) {
        this.python = python;
        this.cpp    = cpp;
    }

    public ActionResult execute(PlanAction plan) throws Exception {
        String req = "{"
            + "\"type\":\"execute\","
            + "\"action_type\":\"" + plan.actionType() + "\","
            + "\"target\":\""      + escapeJson(plan.target()) + "\","
            + "\"value\":\""       + escapeJson(plan.value())  + "\""
            + "}";

        String raw = CPP_ACTIONS.contains(plan.actionType())
            ? cpp.send(req)
            : python.send(req);

        boolean success = PythonBridge.extractBool(raw, "success");
        String  output  = PythonBridge.extractStr(raw, "output");
        String  error   = PythonBridge.extractStr(raw, "error");
        return new ActionResult(success, output, error.isEmpty() ? null : error);
    }

    private static String escapeJson(String s) {
        if (s == null) return "";
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r");
    }
}