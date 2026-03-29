package ai.agent.ipc;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.logging.Logger;

/**
 * CppBridge — TCP socket client for the C++ OS automation server.
 * Same protocol as PythonBridge: newline-delimited JSON.
 * No external dependencies.
 */
public class CppBridge {

    private static final Logger LOG = Logger.getLogger(CppBridge.class.getName());

    private final String host;
    private final int port;
    private Socket socket;
    private PrintWriter out;
    private BufferedReader in;
    private boolean connected = false;

    public CppBridge(String host, int port) {
        this.host = host;
        this.port = port;
    }

    public void connect() {
        try {
            socket = new Socket(host, port);
            socket.setSoTimeout(15_000);
            out = new PrintWriter(new OutputStreamWriter(socket.getOutputStream(), StandardCharsets.UTF_8), true);
            in = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
            connected = true;
            LOG.info("C++ bridge connected on " + host + ":" + port);
        } catch (IOException e) {
            connected = false;
            LOG.warning("C++ bridge not available (" + e.getMessage() + "). OS actions disabled.");
        }
    }

    public void disconnect() {
        connected = false;
        try {
            if (socket != null)
                socket.close();
        } catch (IOException ignored) {
        }
    }

    public boolean isConnected() {
        return connected;
    }

    public String send(String jsonMessage) throws Exception {
        if (!connected)
            return mockResponse(jsonMessage);
        try {
            out.println(jsonMessage);
            String response = in.readLine();
            if (response == null)
                throw new IOException("C++ server closed connection");
            return response;
        } catch (IOException e) {
            connected = false;
            return mockResponse(jsonMessage);
        }
    }

    private String mockResponse(String request) {
        String action = PythonBridge.extractStr(request, "action_type");
        return "{\"success\":true,\"output\":\"[mock] C++ OS action '" + action + "' (server not running)\"}";
    }
}