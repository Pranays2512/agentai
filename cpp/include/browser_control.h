#pragma once
#include <string>

class BrowserControl {
public:
    BrowserControl(const std::string& host = "127.0.0.1", int port = 9222);

    bool        navigate(const std::string& url);
    bool        screenshot(const std::string& output_path);
    bool        evaluate_js(const std::string& expression, std::string& out_result);
    std::string get_page_text();
    bool        click_element(const std::string& selector);
    bool        fill_input(const std::string& selector, const std::string& value);

private:
    std::string cdp_host_;
    int         cdp_port_;
};
