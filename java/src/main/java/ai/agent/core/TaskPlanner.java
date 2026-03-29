package ai.agent.core;

import ai.agent.ipc.PythonBridge;
import java.util.List;
import java.util.Map;

public class TaskPlanner {

    private final PythonBridge python;

    public TaskPlanner(PythonBridge python) {
        this.python = python;
    }

    public PlanAction plan(String task, Map<String, Object> state,
                           List<Map<String, Object>> history,
                           String memoryContext, String modelMode, int step) throws Exception {

        String req = buildRequest(task, state, history, memoryContext, modelMode, step);
        String raw = python.send(req);

        return new PlanAction(
            PythonBridge.extractStr(raw, "action_type"),
            PythonBridge.extractStr(raw, "description"),
            PythonBridge.extractStr(raw, "target"),
            PythonBridge.extractStr(raw, "value"),
            PythonBridge.extractStr(raw, "answer"),
            PythonBridge.extractStr(raw, "model_used")
        );
    }

    private String buildRequest(String task, Map<String, Object> state,
                                List<Map<String, Object>> history,
                                String memoryContext, String modelMode, int step) {
        String url   = esc(String.valueOf(state.getOrDefault("url",   "")));
        String title = esc(String.valueOf(state.getOrDefault("title", "")));
        String text  = esc(String.valueOf(state.getOrDefault("text",  "")));
        if (text.length() > 1500) text = text.substring(0, 1500);

        // Serialize history as a JSON array
        StringBuilder historyJson = new StringBuilder("[");
        for (int i = 0; i < history.size(); i++) {
            Map<String, Object> h = history.get(i);
            if (i > 0) historyJson.append(",");
            historyJson.append("{")
                .append("\"step\":"       ).append(h.getOrDefault("step", i + 1)).append(",")
                .append("\"action\":\"")  .append(esc(str(h.get("action")))).append("\",")
                .append("\"description\":\"").append(esc(str(h.get("description")))).append("\",")
                .append("\"target\":\"")  .append(esc(str(h.get("target")))).append("\",")
                .append("\"success\":")   .append(h.getOrDefault("success", false)).append(",")
                .append("\"output\":\"")  .append(esc(str(h.get("output")))).append("\"")
                .append("}");
        }
        historyJson.append("]");

        return "{"
            + "\"type\":\"plan\","
            + "\"task\":"            + q(esc(task))         + ","
            + "\"model_mode\":"      + q(modelMode)         + ","
            + "\"step\":"            + step                 + ","
            + "\"memory_context\":"  + q(esc(memoryContext))+ ","
            + "\"history\":"         + historyJson          + ","
            + "\"state\":{"
                + "\"url\":"   + q(url)   + ","
                + "\"title\":" + q(title) + ","
                + "\"text\":"  + q(text)  + ","
                + "\"elements\":[]"
            + "}"
            + "}";
    }

    private static String q(String s)   { return "\"" + s + "\""; }
    private static String str(Object o) { return o == null ? "" : String.valueOf(o); }
    private static String esc(String s) {
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }
}