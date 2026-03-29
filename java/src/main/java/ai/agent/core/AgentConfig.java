package ai.agent.core;

import java.io.*;
import java.nio.file.*;

public class AgentConfig {

    public final IpcConfig ipc;
    public final MemoryConfig memory;
    public final BrowserConfig browser;
    public final OsConfig os;
    public final RoutingConfig routing;

    public record IpcConfig(String pythonHost, int pythonPort, String cppHost, int cppPort) {
    }

    public record MemoryConfig(int shortTermSize, String longTermDb, String vectorStore) {
    }

    public record BrowserConfig(boolean headless, int timeoutMs) {
    }

    public record OsConfig(int actionDelayMs, boolean screenshotOnError) {
    }

    public record RoutingConfig(String mode, String defaultLocal, String defaultCloud, boolean privacyMode) {
    }

    private AgentConfig(IpcConfig ipc, MemoryConfig memory, BrowserConfig browser,
            OsConfig os, RoutingConfig routing) {
        this.ipc = ipc;
        this.memory = memory;
        this.browser = browser;
        this.os = os;
        this.routing = routing;
    }

    public static AgentConfig load(String path) throws IOException {
        String pythonHost = "127.0.0.1";
        int pythonPort = 7700;
        String cppHost = "127.0.0.1";
        int cppPort = 7701;
        int shortTermSize = 20;
        String ltDb = "memory/agent_memory.db", vectors = "memory/vectors";
        boolean headless = true;
        int timeoutMs = 15000;
        int actionDelayMs = 200;
        boolean screenshotOnError = true;
        String routeMode = "auto", defLocal = "llama3.2", defCloud = "claude-sonnet-4-6";
        boolean privacyMode = false;

        if (Files.exists(Path.of(path))) {
            for (String line : Files.readAllLines(Path.of(path))) {
                String t = line.trim();
                if (t.startsWith("#") || !t.contains(":"))
                    continue;
                String[] kv = t.split(":", 2);
                String k = kv[0].trim();
                // Strip inline comments and quotes from value
                String v = kv[1].trim();
                int commentIdx = v.indexOf('#');
                if (commentIdx >= 0)
                    v = v.substring(0, commentIdx).trim();
                v = v.replaceAll("\"", "").trim();
                if (v.isEmpty())
                    continue;
                switch (k) {
                    case "python_port" -> pythonPort = Integer.parseInt(v);
                    case "cpp_port" -> cppPort = Integer.parseInt(v);
                    case "short_term_size" -> shortTermSize = Integer.parseInt(v);
                    case "long_term_db" -> ltDb = v;
                    case "vector_store" -> vectors = v;
                    case "headless" -> headless = Boolean.parseBoolean(v);
                    case "timeout_ms" -> timeoutMs = Integer.parseInt(v);
                    case "action_delay_ms" -> actionDelayMs = Integer.parseInt(v);
                    case "mode" -> routeMode = v;
                    case "default_local" -> defLocal = v;
                    case "default_cloud" -> defCloud = v;
                    case "privacy_mode" -> privacyMode = Boolean.parseBoolean(v);
                }
            }
        }

        return new AgentConfig(
                new IpcConfig(pythonHost, pythonPort, cppHost, cppPort),
                new MemoryConfig(shortTermSize, ltDb, vectors),
                new BrowserConfig(headless, timeoutMs),
                new OsConfig(actionDelayMs, screenshotOnError),
                new RoutingConfig(routeMode, defLocal, defCloud, privacyMode));
    }
}