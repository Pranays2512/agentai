package ai.agent.ipc;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.logging.Logger;

/**
 * PythonBridge — TCP socket client that talks to the Python IPC server.
 * Protocol: newline-delimited JSON. No external dependencies.
 */
public class PythonBridge {

    private static final Logger LOG = Logger.getLogger(PythonBridge.class.getName());

    private final String host;
    private final int    port;
    private Socket        socket;
    private PrintWriter   out;
    private BufferedReader in;
    private boolean       connected = false;

    public PythonBridge(String host, int port) {
        this.host = host;
        this.port = port;
    }

    public void connect() {
        try {
            socket = new Socket(host, port);
            socket.setSoTimeout(30_000);
            out = new PrintWriter(new OutputStreamWriter(socket.getOutputStream(), StandardCharsets.UTF_8), true);
            in  = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
            connected = true;
            LOG.info("Python bridge connected on " + host + ":" + port);
        } catch (IOException e) {
            connected = false;
            LOG.warning("Python bridge not available (" + e.getMessage() + "). Running in mock mode.");
        }
    }

    public void disconnect() {
        connected = false;
        try { if (socket != null) socket.close(); } catch (IOException ignored) {}
    }

    public boolean isConnected() { return connected; }

    public String send(String jsonMessage) throws Exception {
        if (!connected) return mockResponse(jsonMessage);
        try {
            out.println(jsonMessage);
            String response = in.readLine();
            if (response == null) throw new IOException("Python server closed connection");
            return response;
        } catch (IOException e) {
            connected = false;
            LOG.warning("Python bridge lost connection: " + e.getMessage());
            return mockResponse(jsonMessage);
        }
    }

    public Map<String, Object> getState() throws Exception {
        String raw = send("{\"type\":\"get_state\"}");
        Map<String, Object> state = new HashMap<>();
        state.put("url",      extractStr(raw, "url"));
        state.put("title",    extractStr(raw, "title"));
        state.put("text",     extractStr(raw, "text"));
        state.put("elements", new java.util.ArrayList<>());
        return state;
    }

    public String buildPlanRequest(String task, Map<String, Object> state,
                                   java.util.List<Map<String, Object>> history,
                                   String memoryContext, String modelMode, int step) {
        String stateUrl   = escape(String.valueOf(state.getOrDefault("url", "")));
        String stateTitle = escape(String.valueOf(state.getOrDefault("title", "")));
        String stateText  = escape(String.valueOf(state.getOrDefault("text", "")));
        if (stateText.length() > 1500) stateText = stateText.substring(0, 1500);

        return "{"
            + "\"type\":\"plan\","
            + "\"task\":" + quote(escape(task)) + ","
            + "\"state\":{"
                + "\"url\":"   + quote(stateUrl)   + ","
                + "\"title\":" + quote(stateTitle) + ","
                + "\"text\":"  + quote(stateText)  + ","
                + "\"elements\":[]"
            + "},"
            + "\"memory_context\":" + quote(escape(memoryContext)) + ","
            + "\"model_mode\":"     + quote(modelMode) + ","
            + "\"step\":"           + step + ","
            + "\"history\":[]"
            + "}";
    }

    public static String extractStr(String json, String key) {
        String search = "\"" + key + "\"";
        int ki = json.indexOf(search);
        if (ki < 0) return "";
        int colon = json.indexOf(':', ki + search.length());
        if (colon < 0) return "";
        int q1 = json.indexOf('"', colon + 1);
        if (q1 < 0) return "";
        int q2 = json.indexOf('"', q1 + 1);
        if (q2 < 0) return "";
        return json.substring(q1 + 1, q2);
    }

    public static boolean extractBool(String json, String key) {
        String search = "\"" + key + "\":";
        int ki = json.indexOf(search);
        if (ki < 0) return false;
        String after = json.substring(ki + search.length()).trim();
        return after.startsWith("true");
    }

    private static String quote(String s)  { return "\"" + s + "\""; }

    private static String escape(String s) {
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }

    private String mockResponse(String request) {
        String type = extractStr(request, "type");
        return switch (type) {
            case "get_state" ->
                "{\"url\":\"about:blank\",\"title\":\"mock\",\"text\":\"\",\"elements\":[]}";
            case "plan" ->
                "{\"action_type\":\"DONE\",\"description\":\"Mock\",\"target\":\"\","
                + "\"value\":\"\",\"answer\":\"Python server not running. Start: python python/server.py\","
                + "\"model_used\":\"mock\"}";
            case "execute" ->
                "{\"success\":true,\"output\":\"mock\"}";
            default ->
                "{\"success\":false,\"error\":\"unknown type\"}";
        };
    }
}