#define _POSIX_C_SOURCE 200809L

#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <netdb.h>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <sys/time.h>
#include <strings.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

#define COMMAND_MAX 16384

typedef struct {
    char monolith_file[PATH_MAX];
    char test_command[4096];
    bool has_test_command;
} prompt_config;

typedef struct {
    bool success;
    int compile_attempts;
    int repair_loops;
    int unresolved_refs;
    double time_seconds;
    int tokens_used;
    bool tests_ran;
    bool tests_passed;
} metrics;

static void fail(const char *format, ...) {
    va_list args;

    va_start(args, format);
    vfprintf(stderr, format, args);
    va_end(args);
    fputc('\n', stderr);
    exit(1);
}

static void strip_newline(char *value) {
    size_t length = strlen(value);

    while (length > 0 && (value[length - 1] == '\n' || value[length - 1] == '\r')) {
        value[--length] = '\0';
    }
}

static char *trim_in_place(char *value) {
    char *start = value;
    char *end;

    while (*start != '\0' && isspace((unsigned char)*start)) {
        start++;
    }

    if (*start == '\0') {
        return start;
    }

    end = start + strlen(start) - 1;
    while (end > start && isspace((unsigned char)*end)) {
        *end-- = '\0';
    }

    return start;
}

static int ensure_directory(const char *path) {
    char buffer[PATH_MAX];
    size_t index;
    size_t length;

    if (snprintf(buffer, sizeof(buffer), "%s", path) >= (int)sizeof(buffer)) {
        return -1;
    }

    length = strlen(buffer);
    if (length == 0) {
        return 0;
    }

    if (buffer[length - 1] == '/') {
        buffer[length - 1] = '\0';
    }

    for (index = 1; buffer[index] != '\0'; index++) {
        if (buffer[index] == '/') {
            buffer[index] = '\0';
            if (mkdir(buffer, 0777) != 0 && errno != EEXIST) {
                return -1;
            }
            buffer[index] = '/';
        }
    }

    if (mkdir(buffer, 0777) != 0 && errno != EEXIST) {
        return -1;
    }

    return 0;
}

static int parent_directory(const char *path, char *buffer, size_t size) {
    const char *slash = strrchr(path, '/');

    if (slash == NULL) {
        return snprintf(buffer, size, ".") >= (int)size ? -1 : 0;
    }

    if (slash == path) {
        return snprintf(buffer, size, "/") >= (int)size ? -1 : 0;
    }

    if ((size_t)(slash - path) >= size) {
        return -1;
    }

    memcpy(buffer, path, (size_t)(slash - path));
    buffer[slash - path] = '\0';
    return 0;
}

static int join_path(char *buffer, size_t size, const char *left, const char *right) {
    if (right[0] == '/') {
        return snprintf(buffer, size, "%s", right) >= (int)size ? -1 : 0;
    }

    return snprintf(buffer, size, "%s/%s", left, right) >= (int)size ? -1 : 0;
}

static int copy_file(const char *source_path, const char *target_path) {
    FILE *source;
    FILE *target;
    char chunk[8192];
    size_t bytes;
    char target_parent[PATH_MAX];

    if (parent_directory(target_path, target_parent, sizeof(target_parent)) != 0) {
        return -1;
    }

    if (ensure_directory(target_parent) != 0) {
        return -1;
    }

    source = fopen(source_path, "rb");
    if (source == NULL) {
        return -1;
    }

    target = fopen(target_path, "wb");
    if (target == NULL) {
        fclose(source);
        return -1;
    }

    while ((bytes = fread(chunk, 1, sizeof(chunk), source)) > 0) {
        if (fwrite(chunk, 1, bytes, target) != bytes) {
            fclose(source);
            fclose(target);
            return -1;
        }
    }

    fclose(source);
    fclose(target);
    return 0;
}

static int read_prompt(const char *prompt_path, prompt_config *config) {
    FILE *prompt;
    char line[8192];

    memset(config, 0, sizeof(*config));

    prompt = fopen(prompt_path, "r");
    if (prompt == NULL) {
        return -1;
    }

    while (fgets(line, sizeof(line), prompt) != NULL) {
        char *colon;
        char *key;
        char *value;

        strip_newline(line);
        key = trim_in_place(line);

        if (*key == '\0' || *key == '#') {
            continue;
        }

        colon = strchr(key, ':');
        if (colon == NULL) {
            continue;
        }

        *colon = '\0';
        value = trim_in_place(colon + 1);

        if (strcmp(key, "MONOLITH_FILE") == 0) {
            if (snprintf(config->monolith_file, sizeof(config->monolith_file), "%s", value) >=
                (int)sizeof(config->monolith_file)) {
                fclose(prompt);
                return -1;
            }
        } else if (strcmp(key, "TEST_COMMAND") == 0) {
            if (snprintf(config->test_command, sizeof(config->test_command), "%s", value) >=
                (int)sizeof(config->test_command)) {
                fclose(prompt);
                return -1;
            }
            config->has_test_command = true;
        }
    }

    fclose(prompt);
    return config->monolith_file[0] == '\0' ? -1 : 0;
}

static int shell_quote(const char *input, char *buffer, size_t size) {
    size_t used = 0;

    if (size < 3) {
        return -1;
    }

    buffer[used++] = '\'';

    while (*input != '\0') {
        if (*input == '\'') {
            const char *escape = "'\"'\"'";
            size_t escape_length = strlen(escape);
            if (used + escape_length >= size) {
                return -1;
            }
            memcpy(buffer + used, escape, escape_length);
            used += escape_length;
        } else {
            if (used + 1 >= size) {
                return -1;
            }
            buffer[used++] = *input;
        }
        input++;
    }

    if (used + 2 > size) {
        return -1;
    }

    buffer[used++] = '\'';
    buffer[used] = '\0';
    return 0;
}

static int execute_logged_command(const char *inner_command, const char *log_path) {
    char quoted_command[COMMAND_MAX];
    char quoted_log[PATH_MAX * 2];
    char shell_command[COMMAND_MAX];
    int status;

    if (shell_quote(inner_command, quoted_command, sizeof(quoted_command)) != 0) {
        return -1;
    }

    if (shell_quote(log_path, quoted_log, sizeof(quoted_log)) != 0) {
        return -1;
    }

    if (snprintf(shell_command,
                 sizeof(shell_command),
                 "sh -lc %s >> %s 2>&1",
                 quoted_command,
                 quoted_log) >= (int)sizeof(shell_command)) {
        return -1;
    }

    status = system(shell_command);
    if (status == -1) {
        return -1;
    }

    if (WIFEXITED(status)) {
        return WEXITSTATUS(status);
    }

    return 1;
}

static int count_unresolved_references(const char *log_path) {
    FILE *log_file;
    char line[4096];
    int count = 0;

    log_file = fopen(log_path, "r");
    if (log_file == NULL) {
        return 0;
    }

    while (fgets(line, sizeof(line), log_file) != NULL) {
        if (strstr(line, "undefined reference") != NULL ||
            strstr(line, "unresolved symbol") != NULL ||
            strstr(line, "undeclared") != NULL ||
            strstr(line, "implicit declaration") != NULL) {
            count++;
        }
    }

    fclose(log_file);
    return count;
}

static int split_monolith(const char *monolith_path, const char *output_dir, char *error, size_t error_size) {
    FILE *monolith;
    FILE *current_output = NULL;
    char line[8192];
    int module_count = 0;

    monolith = fopen(monolith_path, "r");
    if (monolith == NULL) {
        snprintf(error, error_size, "unable to open monolith for splitting");
        return -1;
    }

    while (fgets(line, sizeof(line), monolith) != NULL) {
        char *trimmed = line;

        while (*trimmed != '\0' && isspace((unsigned char)*trimmed)) {
            trimmed++;
        }

        if (strncmp(trimmed, "// MODULE_FILE:", 15) == 0) {
            char *relative_path = trim_in_place(trimmed + 15);
            char output_path[PATH_MAX];
            char output_parent[PATH_MAX];

            strip_newline(relative_path);

            if (relative_path[0] == '\0') {
                fclose(monolith);
                if (current_output != NULL) {
                    fclose(current_output);
                }
                snprintf(error, error_size, "empty module marker encountered");
                return -1;
            }

            if (relative_path[0] == '/' || strstr(relative_path, "..") != NULL) {
                fclose(monolith);
                if (current_output != NULL) {
                    fclose(current_output);
                }
                snprintf(error, error_size, "unsafe module path: %.200s", relative_path);
                return -1;
            }

            if (current_output != NULL) {
                fclose(current_output);
                current_output = NULL;
            }

            if (join_path(output_path, sizeof(output_path), output_dir, relative_path) != 0 ||
                parent_directory(output_path, output_parent, sizeof(output_parent)) != 0 ||
                ensure_directory(output_parent) != 0) {
                fclose(monolith);
                snprintf(error, error_size, "unable to create output path for %.200s", relative_path);
                return -1;
            }

            current_output = fopen(output_path, "w");
            if (current_output == NULL) {
                fclose(monolith);
                snprintf(error, error_size, "unable to open output file %.200s", output_path);
                return -1;
            }

            module_count++;
            continue;
        }

        if (current_output != NULL && fputs(line, current_output) == EOF) {
            fclose(monolith);
            fclose(current_output);
            snprintf(error, error_size, "unable to write split output");
            return -1;
        }
    }

    fclose(monolith);
    if (current_output != NULL) {
        fclose(current_output);
    }

    if (module_count == 0) {
        snprintf(error, error_size, "no MODULE_FILE markers found");
        return -1;
    }

    return module_count;
}

static double elapsed_seconds(const struct timespec *start, const struct timespec *end) {
    double seconds = (double)(end->tv_sec - start->tv_sec);
    double nanoseconds = (double)(end->tv_nsec - start->tv_nsec) / 1000000000.0;
    return seconds + nanoseconds;
}

static int read_stream(FILE *stream, char **output) {
    char *buffer = NULL;
    size_t capacity = 4096;
    size_t length = 0;
    size_t bytes;
    char chunk[4096];

    buffer = malloc(capacity);
    if (buffer == NULL) {
        return -1;
    }

    while ((bytes = fread(chunk, 1, sizeof(chunk), stream)) > 0) {
        if (length + bytes + 1 > capacity) {
            char *resized;

            while (length + bytes + 1 > capacity) {
                capacity *= 2;
            }

            resized = realloc(buffer, capacity);
            if (resized == NULL) {
                free(buffer);
                return -1;
            }
            buffer = resized;
        }

        memcpy(buffer + length, chunk, bytes);
        length += bytes;
    }

    if (ferror(stream)) {
        free(buffer);
        return -1;
    }

    buffer[length] = '\0';
    *output = buffer;
    return 0;
}

static int build_runtime_monolith(const char *model, const char *prompt_text, char **monolith_out) {
    char *buffer;
    size_t needed;

    (void)model;

    needed = strlen(prompt_text);
    buffer = malloc(needed + 1);
    if (buffer == NULL) {
        return -1;
    }

    memcpy(buffer, prompt_text, needed + 1);

    *monolith_out = buffer;
    return 0;
}

static int write_json_string(FILE *stream, const char *value) {
    const unsigned char *cursor = (const unsigned char *)value;

    if (fputc('"', stream) == EOF) {
        return -1;
    }

    while (*cursor != '\0') {
        switch (*cursor) {
            case '\\':
                if (fputs("\\\\", stream) == EOF) {
                    return -1;
                }
                break;
            case '"':
                if (fputs("\\\"", stream) == EOF) {
                    return -1;
                }
                break;
            case '\n':
                if (fputs("\\n", stream) == EOF) {
                    return -1;
                }
                break;
            case '\r':
                if (fputs("\\r", stream) == EOF) {
                    return -1;
                }
                break;
            case '\t':
                if (fputs("\\t", stream) == EOF) {
                    return -1;
                }
                break;
            default:
                if (*cursor < 0x20) {
                    if (fprintf(stream, "\\u%04x", (unsigned int)*cursor) < 0) {
                        return -1;
                    }
                } else if (fputc((int)*cursor, stream) == EOF) {
                    return -1;
                }
                break;
        }
        cursor++;
    }

    if (fputc('"', stream) == EOF) {
        return -1;
    }
    return 0;
}

static int write_runtime_payload(FILE *stream, const char *model, const char *monolith, int context_limit) {
    if (fputs("{\"model\":", stream) == EOF) {
        return -1;
    }
    if (write_json_string(stream, model) != 0) {
        return -1;
    }
    if (fputs(",\"prompt\":", stream) == EOF) {
        return -1;
    }
    if (write_json_string(stream, monolith) != 0) {
        return -1;
    }
    if (fprintf(stream,
                ",\"stream\":false,\"options\":{\"temperature\":0,\"num_ctx\":%d}}",
                context_limit) < 0) {
        return -1;
    }
    return 0;
}

static bool env_truthy(const char *name) {
    const char *value = getenv(name);

    if (value == NULL || value[0] == '\0') {
        return false;
    }

    return strcmp(value, "0") != 0 && strcasecmp(value, "false") != 0 &&
           strcasecmp(value, "no") != 0 && strcasecmp(value, "off") != 0;
}

static int write_text_file(const char *path, const char *contents) {
    char parent[PATH_MAX];
    FILE *file;

    if (parent_directory(path, parent, sizeof(parent)) != 0) {
        return -1;
    }

    if (ensure_directory(parent) != 0) {
        return -1;
    }

    file = fopen(path, "w");
    if (file == NULL) {
        return -1;
    }

    if (fputs(contents, file) == EOF) {
        fclose(file);
        return -1;
    }

    fclose(file);
    return 0;
}

static int default_trace_dir(char *buffer, size_t size) {
    const char *configured = getenv("TEMPLE_TRACE_DIR");
    const char *home;

    if (configured != NULL && configured[0] != '\0') {
        return snprintf(buffer, size, "%s", configured) >= (int)size ? -1 : 0;
    }

    home = getenv("HOME");
    if (home == NULL || home[0] == '\0') {
        return -1;
    }

    return snprintf(buffer, size, "%s/.temple/traces", home) >= (int)size ? -1 : 0;
}

static int write_runtime_trace(const char *mode,
                               const char *model,
                               const char *prompt_text,
                               const char *monolith,
                               int context_limit,
                               bool payload_mode,
                               char *trace_path_out,
                               size_t trace_path_size) {
    char trace_dir[PATH_MAX];
    char trace_id[128];
    char trace_json_path[PATH_MAX];
    char trace_monolith_path[PATH_MAX];
    char timestamp[64];
    struct timespec now;
    struct tm utc_time;
    const char *trace_level = getenv("TEMPLE_TRACE_LEVEL");
    bool full_trace = trace_level != NULL && strcasecmp(trace_level, "full") == 0;
    FILE *trace_file;

    if (default_trace_dir(trace_dir, sizeof(trace_dir)) != 0) {
        return -1;
    }

    if (ensure_directory(trace_dir) != 0) {
        return -1;
    }

    if (clock_gettime(CLOCK_REALTIME, &now) != 0) {
        return -1;
    }

    if (gmtime_r(&now.tv_sec, &utc_time) == NULL) {
        return -1;
    }

    if (strftime(timestamp, sizeof(timestamp), "%Y-%m-%dT%H:%M:%SZ", &utc_time) == 0) {
        return -1;
    }

    if (snprintf(trace_id,
                 sizeof(trace_id),
                 "%04d%02d%02d-%02d%02d%02d-%09ld-%ld",
                 utc_time.tm_year + 1900,
                 utc_time.tm_mon + 1,
                 utc_time.tm_mday,
                 utc_time.tm_hour,
                 utc_time.tm_min,
                 utc_time.tm_sec,
                 now.tv_nsec,
                 (long)getpid()) >= (int)sizeof(trace_id)) {
        return -1;
    }

    if (snprintf(trace_json_path, sizeof(trace_json_path), "%s/%s.json", trace_dir, trace_id) >=
        (int)sizeof(trace_json_path)) {
        return -1;
    }

    trace_file = fopen(trace_json_path, "w");
    if (trace_file == NULL) {
        return -1;
    }

    if (fputs("{\n", trace_file) == EOF ||
        fputs("  \"engine\": \"temple-c-runtime\",\n", trace_file) == EOF ||
        fputs("  \"routing_marker\": \"temple-c-runtime\",\n", trace_file) == EOF ||
        fputs("  \"validation\": \"ok\",\n", trace_file) == EOF ||
        fputs("  \"trace_version\": 1,\n", trace_file) == EOF ||
        fputs("  \"timestamp_utc\": ", trace_file) == EOF ||
        write_json_string(trace_file, timestamp) != 0 ||
        fputs(",\n  \"mode\": ", trace_file) == EOF ||
        write_json_string(trace_file, mode) != 0 ||
        fputs(",\n  \"model\": ", trace_file) == EOF ||
        write_json_string(trace_file, model) != 0 ||
        fputs(",\n  \"trace_level\": ", trace_file) == EOF ||
        write_json_string(trace_file, full_trace ? "full" : "basic") != 0 ||
        fprintf(trace_file,
                ",\n  \"process_id\": %ld,\n  \"payload_mode\": %s,\n  \"context_limit\": %d,\n  \"prompt_bytes\": %zu,\n  \"monolith_bytes\": %zu",
                (long)getpid(),
                payload_mode ? "true" : "false",
                context_limit,
                strlen(prompt_text),
                strlen(monolith)) < 0) {
        fclose(trace_file);
        return -1;
    }

    if (full_trace) {
        if (snprintf(trace_monolith_path,
                     sizeof(trace_monolith_path),
                     "%s/%s.monolith.txt",
                     trace_dir,
                     trace_id) >= (int)sizeof(trace_monolith_path)) {
            fclose(trace_file);
            return -1;
        }

        if (write_text_file(trace_monolith_path, monolith) != 0) {
            fclose(trace_file);
            return -1;
        }

        if (fputs(",\n  \"monolith_path\": ", trace_file) == EOF ||
            write_json_string(trace_file, trace_monolith_path) != 0) {
            fclose(trace_file);
            return -1;
        }
    }

    if (fputs("\n}\n", trace_file) == EOF) {
        fclose(trace_file);
        return -1;
    }

    fclose(trace_file);

    if (trace_path_out != NULL && trace_path_size > 0) {
        if (snprintf(trace_path_out, trace_path_size, "%s", trace_json_path) >= (int)trace_path_size) {
            return -1;
        }
    }

    return 0;
}

static int parse_hex_digit(int value) {
    if (value >= '0' && value <= '9') {
        return value - '0';
    }
    if (value >= 'a' && value <= 'f') {
        return 10 + (value - 'a');
    }
    if (value >= 'A' && value <= 'F') {
        return 10 + (value - 'A');
    }
    return -1;
}

static int append_utf8_codepoint(char **buffer, size_t *length, size_t *capacity, unsigned int codepoint) {
    unsigned char encoded[4];
    size_t encoded_length = 0;
    char *resized;

    if (codepoint <= 0x7F) {
        encoded[0] = (unsigned char)codepoint;
        encoded_length = 1;
    } else if (codepoint <= 0x7FF) {
        encoded[0] = (unsigned char)(0xC0 | ((codepoint >> 6) & 0x1F));
        encoded[1] = (unsigned char)(0x80 | (codepoint & 0x3F));
        encoded_length = 2;
    } else {
        encoded[0] = (unsigned char)(0xE0 | ((codepoint >> 12) & 0x0F));
        encoded[1] = (unsigned char)(0x80 | ((codepoint >> 6) & 0x3F));
        encoded[2] = (unsigned char)(0x80 | (codepoint & 0x3F));
        encoded_length = 3;
    }

    while (*length + encoded_length + 1 > *capacity) {
        *capacity *= 2;
    }

    resized = realloc(*buffer, *capacity);
    if (resized == NULL) {
        return -1;
    }
    *buffer = resized;
    memcpy(*buffer + *length, encoded, encoded_length);
    *length += encoded_length;
    (*buffer)[*length] = '\0';
    return 0;
}

static int parse_json_string_field(const char *json, const char *field_name, char **value_out) {
    size_t pattern_length;
    char *pattern;
    const char *cursor;
    size_t capacity = 256;
    size_t length = 0;
    char *buffer = NULL;

    pattern_length = strlen(field_name) + 2;
    pattern = malloc(pattern_length + 1);
    if (pattern == NULL) {
        return -1;
    }
    snprintf(pattern, pattern_length + 1, "\"%s\"", field_name);

    cursor = strstr(json, pattern);
    free(pattern);
    if (cursor == NULL) {
        return 1;
    }

    cursor += pattern_length;
    while (*cursor != '\0' && isspace((unsigned char)*cursor)) {
        cursor++;
    }
    if (*cursor != ':') {
        return -1;
    }
    cursor++;
    while (*cursor != '\0' && isspace((unsigned char)*cursor)) {
        cursor++;
    }
    if (*cursor != '"') {
        return -1;
    }
    cursor++;

    buffer = malloc(capacity);
    if (buffer == NULL) {
        return -1;
    }
    buffer[0] = '\0';

    while (*cursor != '\0') {
        if (*cursor == '"') {
            *value_out = buffer;
            return 0;
        }

        if (*cursor == '\\') {
            cursor++;
            if (*cursor == '\0') {
                free(buffer);
                return -1;
            }
            switch (*cursor) {
                case '"':
                case '\\':
                case '/':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, (unsigned int)*cursor) != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 'b':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, '\b') != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 'f':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, '\f') != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 'n':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, '\n') != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 'r':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, '\r') != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 't':
                    if (append_utf8_codepoint(&buffer, &length, &capacity, '\t') != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                case 'u': {
                    int digit;
                    unsigned int codepoint = 0;
                    int index;

                    for (index = 0; index < 4; index++) {
                        cursor++;
                        digit = parse_hex_digit((unsigned char)*cursor);
                        if (digit < 0) {
                            free(buffer);
                            return -1;
                        }
                        codepoint = (codepoint << 4) | (unsigned int)digit;
                    }
                    if (append_utf8_codepoint(&buffer, &length, &capacity, codepoint) != 0) {
                        free(buffer);
                        return -1;
                    }
                    break;
                }
                default:
                    free(buffer);
                    return -1;
            }
        } else {
            if (append_utf8_codepoint(&buffer, &length, &capacity, (unsigned int)(unsigned char)*cursor) != 0) {
                free(buffer);
                return -1;
            }
        }
        cursor++;
    }

    free(buffer);
    return -1;
}

static int validate_runtime_monolith(const char *monolith, char *error, size_t error_size) {
    const char *cursor = monolith;

    while (*cursor != '\0' && isspace((unsigned char)*cursor)) {
        cursor++;
    }

    if (*cursor == '\0') {
        snprintf(error, error_size, "runtime prompt is empty");
        return -1;
    }

    return 0;
}

static int parse_adapter_endpoint(char *host, size_t host_size, char *port, size_t port_size, char *path, size_t path_size) {
    const char *env_value = getenv("OLLAMA_HOST");
    const char *raw = (env_value != NULL && env_value[0] != '\0') ? env_value : "127.0.0.1:11434";
    const char *cursor = raw;
    const char *path_start;
    char hostport[512];
    const char *port_part = NULL;

    if (strncmp(cursor, "https://", 8) == 0) {
        return -1;
    }
    if (strncmp(cursor, "http://", 7) == 0) {
        cursor += 7;
    }

    path_start = strchr(cursor, '/');
    if (path_start == NULL) {
        path_start = cursor + strlen(cursor);
    }

    if ((size_t)(path_start - cursor) >= sizeof(hostport)) {
        return -1;
    }
    memcpy(hostport, cursor, (size_t)(path_start - cursor));
    hostport[path_start - cursor] = '\0';

    if (hostport[0] == '[') {
        char *closing = strchr(hostport, ']');
        if (closing == NULL) {
            return -1;
        }
        *closing = '\0';
        if (snprintf(host, host_size, "%s", hostport + 1) >= (int)host_size) {
            return -1;
        }
        if (closing[1] == ':' && closing[2] != '\0') {
            port_part = closing + 2;
        }
    } else {
        char *last_colon = strrchr(hostport, ':');
        char *first_colon = strchr(hostport, ':');
        if (last_colon != NULL && first_colon == last_colon) {
            *last_colon = '\0';
            port_part = last_colon + 1;
        }
        if (snprintf(host, host_size, "%s", hostport) >= (int)host_size) {
            return -1;
        }
    }

    if (host[0] == '\0') {
        return -1;
    }

    if (snprintf(port, port_size, "%s", (port_part != NULL && port_part[0] != '\0') ? port_part : "80") >= (int)port_size) {
        return -1;
    }

    if (*path_start == '\0') {
        if (snprintf(path, path_size, "/api/generate") >= (int)path_size) {
            return -1;
        }
    } else if (strcmp(path_start, "/") == 0) {
        if (snprintf(path, path_size, "/api/generate") >= (int)path_size) {
            return -1;
        }
    } else {
        if (snprintf(path, path_size, "%s/api/generate", path_start) >= (int)path_size) {
            return -1;
        }
    }

    return 0;
}

static int send_all(int fd, const char *buffer, size_t length) {
    size_t sent = 0;

    while (sent < length) {
        ssize_t written = send(fd, buffer + sent, length - sent, 0);
        if (written < 0) {
            return -1;
        }
        if (written == 0) {
            return -1;
        }
        sent += (size_t)written;
    }

    return 0;
}

static int read_http_response(int fd, char **response_out) {
    char *buffer = NULL;
    size_t capacity = 8192;
    size_t length = 0;

    buffer = malloc(capacity);
    if (buffer == NULL) {
        return -1;
    }

    while (true) {
        ssize_t bytes;

        if (length + 4096 + 1 > capacity) {
            char *resized;
            while (length + 4096 + 1 > capacity) {
                capacity *= 2;
            }
            resized = realloc(buffer, capacity);
            if (resized == NULL) {
                free(buffer);
                return -1;
            }
            buffer = resized;
        }

        bytes = recv(fd, buffer + length, 4096, 0);
        if (bytes < 0) {
            free(buffer);
            return -1;
        }
        if (bytes == 0) {
            break;
        }
        length += (size_t)bytes;
    }

    buffer[length] = '\0';
    *response_out = buffer;
    return 0;
}

static int http_status_code(const char *response) {
    const char *space = strchr(response, ' ');
    if (space == NULL || !isdigit((unsigned char)space[1]) || !isdigit((unsigned char)space[2]) || !isdigit((unsigned char)space[3])) {
        return -1;
    }
    return (space[1] - '0') * 100 + (space[2] - '0') * 10 + (space[3] - '0');
}

static const char *http_body_start(const char *response) {
    const char *body = strstr(response, "\r\n\r\n");
    if (body != NULL) {
        return body + 4;
    }
    body = strstr(response, "\n\n");
    if (body != NULL) {
        return body + 2;
    }
    return NULL;
}

static int perform_generate_request(const char *model,
                                    const char *monolith,
                                    int context_limit,
                                    int timeout_seconds,
                                    char **response_text_out,
                                    char *error,
                                    size_t error_size) {
    char host[256];
    char port[32];
    char path[256];
    char *payload = NULL;
    size_t payload_length;
    FILE *payload_stream = NULL;
    char *request = NULL;
    size_t request_length;
    struct addrinfo hints;
    struct addrinfo *result = NULL;
    struct addrinfo *cursor;
    int socket_fd = -1;
    struct timeval timeout;
    char *response = NULL;
    const char *body;
    int status_code;

    if (parse_adapter_endpoint(host, sizeof(host), port, sizeof(port), path, sizeof(path)) != 0) {
        snprintf(error, error_size, "unable to parse adapter endpoint from OLLAMA_HOST");
        return -1;
    }

    payload_stream = open_memstream(&payload, &payload_length);
    if (payload_stream == NULL) {
        snprintf(error, error_size, "unable to allocate runtime payload");
        return -1;
    }
    if (write_runtime_payload(payload_stream, model, monolith, context_limit) != 0 || fclose(payload_stream) != 0) {
        payload_stream = NULL;
        free(payload);
        snprintf(error, error_size, "unable to build runtime payload");
        return -1;
    }
    payload_stream = NULL;

    request_length = (size_t)snprintf(NULL,
                                      0,
                                      "POST %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n%s",
                                      path,
                                      host,
                                      payload_length,
                                      payload);
    request = malloc(request_length + 1);
    if (request == NULL) {
        free(payload);
        snprintf(error, error_size, "unable to allocate HTTP request");
        return -1;
    }
    snprintf(request,
             request_length + 1,
             "POST %s HTTP/1.0\r\nHost: %s\r\nContent-Type: application/json\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n%s",
             path,
             host,
             payload_length,
             payload);

    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, port, &hints, &result) != 0) {
        free(request);
        free(payload);
        snprintf(error, error_size, "unable to resolve adapter host %.120s:%.30s", host, port);
        return -1;
    }

    timeout.tv_sec = timeout_seconds;
    timeout.tv_usec = 0;

    for (cursor = result; cursor != NULL; cursor = cursor->ai_next) {
        socket_fd = socket(cursor->ai_family, cursor->ai_socktype, cursor->ai_protocol);
        if (socket_fd < 0) {
            continue;
        }
        setsockopt(socket_fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        setsockopt(socket_fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
        if (connect(socket_fd, cursor->ai_addr, cursor->ai_addrlen) == 0) {
            break;
        }
        close(socket_fd);
        socket_fd = -1;
    }

    freeaddrinfo(result);
    result = NULL;

    if (socket_fd < 0) {
        free(request);
        free(payload);
        snprintf(error, error_size, "unable to connect to adapter host %.120s:%.30s", host, port);
        return -1;
    }

    if (send_all(socket_fd, request, request_length) != 0 || read_http_response(socket_fd, &response) != 0) {
        close(socket_fd);
        free(request);
        free(payload);
        snprintf(error, error_size, "adapter request failed");
        return -1;
    }
    close(socket_fd);
    free(request);
    free(payload);

    status_code = http_status_code(response);
    body = http_body_start(response);
    if (status_code < 200 || status_code >= 300 || body == NULL) {
        snprintf(error, error_size, "adapter returned HTTP status %d", status_code);
        free(response);
        return -1;
    }

    if (parse_json_string_field(body, "response", response_text_out) == 0) {
        free(response);
        return 0;
    }

    if (parse_json_string_field(body, "error", response_text_out) == 0) {
        snprintf(error, error_size, "adapter error: %s", *response_text_out);
        return -1;
    }

    snprintf(error, error_size, "unable to parse adapter response");
    free(response);
    return -1;
}

static int write_metrics(const char *metrics_path,
                         const char *run_id,
                         const char *snapshot_dir,
                         const char *output_dir,
                         const metrics *result) {
    FILE *file = fopen(metrics_path, "w");

    if (file == NULL) {
        return -1;
    }

    fprintf(file, "{\n");
    fprintf(file, "  \"pipeline\": \"temple\",\n");
    fprintf(file, "  \"run_id\": \"%s\",\n", run_id);
    fprintf(file, "  \"success\": %s,\n", result->success ? "true" : "false");
    fprintf(file, "  \"compile_attempts\": %d,\n", result->compile_attempts);
    fprintf(file, "  \"repair_loops\": %d,\n", result->repair_loops);
    fprintf(file, "  \"unresolved_refs\": %d,\n", result->unresolved_refs);
    fprintf(file, "  \"time_seconds\": %.6f,\n", result->time_seconds);
    fprintf(file, "  \"tokens_used\": %d,\n", result->tokens_used);
    fprintf(file, "  \"tests_ran\": %s,\n", result->tests_ran ? "true" : "false");
    fprintf(file, "  \"tests_passed\": %s,\n", result->tests_passed ? "true" : "false");
    fprintf(file, "  \"snapshot_dir\": \"%s\",\n", snapshot_dir);
    fprintf(file, "  \"output_dir\": \"%s\"\n", output_dir);
    fprintf(file, "}\n");

    fclose(file);
    return 0;
}

static void usage(const char *program_name) {
    fprintf(stderr,
            "usage: %s prompt.temple [--run-id value] [--snapshot-root path] [--output-root path]\n",
            program_name);
}

static void runtime_usage(const char *program_name) {
    fprintf(stderr,
            "usage: %s runtime --model value [--prompt-file path]\n"
            "       %s runtime-call --model value [--prompt-file path] [--context-limit value] [--timeout-seconds value]\n"
            "       %s runtime-payload --model value [--prompt-file path] [--context-limit value]\n"
            "       %s extract-response\n",
            program_name,
            program_name,
            program_name,
            program_name);
}

static int runtime_common(int argc, char **argv, bool payload_mode) {
    const char *model = NULL;
    const char *prompt_path = NULL;
    FILE *prompt_file = stdin;
    char *prompt_text = NULL;
    char *monolith = NULL;
    char validation_error[256];
    char trace_path[PATH_MAX];
    bool debug_enabled = env_truthy("TEMPLE_DEBUG");
    int context_limit = 4096;
    int timeout_seconds = 120;
    int exit_code = 1;
    int index;

    for (index = 2; index < argc; index++) {
        if (strcmp(argv[index], "--model") == 0) {
            if (index + 1 >= argc) {
                runtime_usage(argv[0]);
                goto cleanup;
            }
            model = argv[++index];
        } else if (strcmp(argv[index], "--prompt-file") == 0) {
            if (index + 1 >= argc) {
                runtime_usage(argv[0]);
                goto cleanup;
            }
            prompt_path = argv[++index];
        } else if (strcmp(argv[index], "--context-limit") == 0) {
            if (index + 1 >= argc) {
                runtime_usage(argv[0]);
                goto cleanup;
            }
            context_limit = atoi(argv[++index]);
            if (context_limit <= 0) {
                fprintf(stderr, "invalid context limit\n");
                goto cleanup;
            }
        } else if (strcmp(argv[index], "--timeout-seconds") == 0) {
            if (index + 1 >= argc) {
                runtime_usage(argv[0]);
                goto cleanup;
            }
            timeout_seconds = atoi(argv[++index]);
            if (timeout_seconds <= 0) {
                fprintf(stderr, "invalid timeout seconds\n");
                goto cleanup;
            }
        } else {
            runtime_usage(argv[0]);
            goto cleanup;
        }
    }

    if (model == NULL || model[0] == '\0') {
        runtime_usage(argv[0]);
        goto cleanup;
    }

    if (prompt_path != NULL) {
        prompt_file = fopen(prompt_path, "r");
        if (prompt_file == NULL) {
            fprintf(stderr, "unable to open prompt file %s\n", prompt_path);
            goto cleanup;
        }
    }

    if (read_stream(prompt_file, &prompt_text) != 0) {
        fprintf(stderr, "unable to read runtime prompt input\n");
        goto cleanup;
    }

    if (build_runtime_monolith(model, prompt_text, &monolith) != 0) {
        fprintf(stderr, "unable to build runtime monolith\n");
        goto cleanup;
    }

    if (validate_runtime_monolith(monolith, validation_error, sizeof(validation_error)) != 0) {
        fprintf(stderr, "Temple runtime validation failed: %s\n", validation_error);
        goto cleanup;
    }

    if (payload_mode) {
        if (write_runtime_payload(stdout, model, monolith, context_limit) != 0) {
            fprintf(stderr, "unable to write runtime payload\n");
            goto cleanup;
        }
    } else if (argc > 1 && strcmp(argv[1], "runtime-call") == 0) {
        char *response_text = NULL;

        if (perform_generate_request(model,
                                     monolith,
                                     context_limit,
                                     timeout_seconds,
                                     &response_text,
                                     validation_error,
                                     sizeof(validation_error)) != 0) {
            fprintf(stderr, "Temple upstream request failed: %s\n", validation_error);
            free(response_text);
            goto cleanup;
        }

        if (fputs(response_text, stdout) == EOF) {
            fprintf(stderr, "unable to write runtime response\n");
            free(response_text);
            goto cleanup;
        }
        free(response_text);
    } else if (fputs(monolith, stdout) == EOF) {
        fprintf(stderr, "unable to write runtime monolith\n");
        goto cleanup;
    }

    if (debug_enabled) {
        if (write_runtime_trace(payload_mode ? "runtime-payload" : "runtime",
                                model,
                                prompt_text,
                                monolith,
                                context_limit,
                                payload_mode,
                                trace_path,
                                sizeof(trace_path)) != 0) {
            fprintf(stderr, "Temple debug trace write failed\n");
        } else {
            fprintf(stderr, "Temple trace: %s\n", trace_path);
        }
    }

    exit_code = 0;

cleanup:
    if (prompt_file != NULL && prompt_file != stdin) {
        fclose(prompt_file);
    }
    free(prompt_text);
    free(monolith);
    return exit_code;
}

static int runtime_main(int argc, char **argv) {
    return runtime_common(argc, argv, false);
}

static int runtime_call_main(int argc, char **argv) {
    return runtime_common(argc, argv, false);
}

static int runtime_payload_main(int argc, char **argv) {
    return runtime_common(argc, argv, true);
}

static int extract_response_main(void) {
    char *json = NULL;
    char *response = NULL;
    char *error_message = NULL;
    int status = 1;
    int response_result;

    if (read_stream(stdin, &json) != 0) {
        fprintf(stderr, "unable to read Ollama response\n");
        goto cleanup;
    }

    response_result = parse_json_string_field(json, "response", &response);
    if (response_result == 0) {
        if (fputs(response, stdout) == EOF) {
            fprintf(stderr, "unable to write Ollama response\n");
            goto cleanup;
        }
        status = 0;
        goto cleanup;
    }

    if (parse_json_string_field(json, "error", &error_message) == 0) {
        fprintf(stderr, "Temple upstream request failed: %s\n", error_message);
        goto cleanup;
    }

    fprintf(stderr, "Temple upstream request failed: unable to parse Ollama response\n");

cleanup:
    free(json);
    free(response);
    free(error_message);
    return status;
}

int main(int argc, char **argv) {
    const char *prompt_path = NULL;
    const char *snapshot_root = "snapshots";
    const char *output_root = "output";
    const char *validator_command = getenv("TEMPLE_TCC");
    const char *run_id_override = NULL;
    prompt_config config;
    metrics result = {0};
    struct timespec start_time;
    struct timespec end_time;
    char prompt_dir[PATH_MAX];
    char resolved_monolith[PATH_MAX];
    char run_id[128];
    char snapshot_dir[PATH_MAX];
    char output_dir[PATH_MAX];
    char snapshot_prompt_path[PATH_MAX];
    char snapshot_monolith_path[PATH_MAX];
    char build_log_path[PATH_MAX];
    char metrics_path[PATH_MAX];
    char temp_binary_path[PATH_MAX];
    char compile_inner[COMMAND_MAX];
    char quoted_monolith[PATH_MAX * 2];
    char quoted_temp_binary[PATH_MAX * 2];
    char split_error[512];
    int exit_code = 0;
    int index;

    if (argc > 1 && strcmp(argv[1], "runtime") == 0) {
        return runtime_main(argc, argv);
    }
    if (argc > 1 && strcmp(argv[1], "runtime-call") == 0) {
        return runtime_call_main(argc, argv);
    }
    if (argc > 1 && strcmp(argv[1], "runtime-payload") == 0) {
        return runtime_payload_main(argc, argv);
    }
    if (argc > 1 && strcmp(argv[1], "extract-response") == 0) {
        return extract_response_main();
    }

    if (validator_command == NULL || validator_command[0] == '\0') {
        validator_command = "tcc";
    }

    for (index = 1; index < argc; index++) {
        if (strcmp(argv[index], "--snapshot-root") == 0) {
            if (index + 1 >= argc) {
                usage(argv[0]);
                return 1;
            }
            snapshot_root = argv[++index];
        } else if (strcmp(argv[index], "--output-root") == 0) {
            if (index + 1 >= argc) {
                usage(argv[0]);
                return 1;
            }
            output_root = argv[++index];
        } else if (strcmp(argv[index], "--run-id") == 0) {
            if (index + 1 >= argc) {
                usage(argv[0]);
                return 1;
            }
            run_id_override = argv[++index];
        } else if (argv[index][0] == '-') {
            usage(argv[0]);
            return 1;
        } else if (prompt_path == NULL) {
            prompt_path = argv[index];
        } else {
            usage(argv[0]);
            return 1;
        }
    }

    if (prompt_path == NULL) {
        usage(argv[0]);
        return 1;
    }

    result.compile_attempts = 1;
    result.repair_loops = 0;
    result.tokens_used = 0;

    if (clock_gettime(CLOCK_MONOTONIC, &start_time) != 0) {
        fail("unable to read start time");
    }

    if (parent_directory(prompt_path, prompt_dir, sizeof(prompt_dir)) != 0) {
        fail("unable to determine prompt directory");
    }

    if (read_prompt(prompt_path, &config) != 0) {
        fail("unable to parse prompt %s", prompt_path);
    }

    if (join_path(resolved_monolith, sizeof(resolved_monolith), prompt_dir, config.monolith_file) != 0) {
        fail("unable to resolve monolith path");
    }

    if (run_id_override != NULL) {
        if (snprintf(run_id, sizeof(run_id), "%s", run_id_override) >= (int)sizeof(run_id)) {
            fail("run id is too long");
        }
    } else {
        time_t raw_time = time(NULL);
        struct tm time_info;

        if (localtime_r(&raw_time, &time_info) == NULL) {
            fail("unable to generate run id");
        }

        if (strftime(run_id, sizeof(run_id), "%Y%m%d-%H%M%S", &time_info) == 0) {
            fail("unable to generate run id");
        }

        if (snprintf(run_id + strlen(run_id),
                     sizeof(run_id) - strlen(run_id),
                     "-%ld",
                     (long)getpid()) >= (int)(sizeof(run_id) - strlen(run_id))) {
            fail("unable to finalize run id");
        }
    }

    if (join_path(snapshot_dir, sizeof(snapshot_dir), snapshot_root, run_id) != 0 ||
        join_path(output_dir, sizeof(output_dir), output_root, run_id) != 0 ||
        join_path(snapshot_prompt_path, sizeof(snapshot_prompt_path), snapshot_dir, "prompt.temple") != 0 ||
        join_path(snapshot_monolith_path, sizeof(snapshot_monolith_path), snapshot_dir, "monolith.c") != 0 ||
        join_path(build_log_path, sizeof(build_log_path), snapshot_dir, "build_result.txt") != 0 ||
        join_path(metrics_path, sizeof(metrics_path), snapshot_dir, "metrics.json") != 0 ||
        join_path(temp_binary_path, sizeof(temp_binary_path), snapshot_dir, "temp_bin") != 0) {
        fail("generated path is too long");
    }

    if (ensure_directory(snapshot_dir) != 0 || ensure_directory(output_dir) != 0) {
        fail("unable to create output directories");
    }

    if (copy_file(prompt_path, snapshot_prompt_path) != 0) {
        fail("unable to snapshot prompt");
    }

    if (copy_file(resolved_monolith, snapshot_monolith_path) != 0) {
        fail("unable to snapshot monolith");
    }

    {
        FILE *build_log = fopen(build_log_path, "w");
        if (build_log == NULL) {
            fail("unable to create build log");
        }
        fprintf(build_log, "Temple validator command: %s\n", validator_command);
        fprintf(build_log, "Prompt: %s\n", prompt_path);
        fprintf(build_log, "Monolith: %s\n\n", resolved_monolith);
        fclose(build_log);
    }

    if (shell_quote(snapshot_monolith_path, quoted_monolith, sizeof(quoted_monolith)) != 0 ||
        shell_quote(temp_binary_path, quoted_temp_binary, sizeof(quoted_temp_binary)) != 0) {
        fail("unable to quote validator command");
    }

    if (snprintf(compile_inner,
                 sizeof(compile_inner),
                 "%s %s -o %s",
                 validator_command,
                 quoted_monolith,
                 quoted_temp_binary) >= (int)sizeof(compile_inner)) {
        fail("validator command is too long");
    }

    exit_code = execute_logged_command(compile_inner, build_log_path);
    result.unresolved_refs = count_unresolved_references(build_log_path);

    if (exit_code == 0) {
        if (split_monolith(snapshot_monolith_path, output_dir, split_error, sizeof(split_error)) < 0) {
            FILE *build_log = fopen(build_log_path, "a");
            if (build_log != NULL) {
                fprintf(build_log, "\nSplit failed: %s\n", split_error);
                fclose(build_log);
            }
            exit_code = 1;
        }
    }

    if (exit_code == 0 && config.has_test_command) {
        setenv("TEMPLE_OUTPUT_DIR", output_dir, 1);
        setenv("TEMPLE_RUN_ID", run_id, 1);
        setenv("TEMPLE_PROMPT_DIR", prompt_dir, 1);
        result.tests_ran = true;
        result.tests_passed = execute_logged_command(config.test_command, build_log_path) == 0;
        if (!result.tests_passed) {
            exit_code = 1;
        }
    }

    if (clock_gettime(CLOCK_MONOTONIC, &end_time) != 0) {
        fail("unable to read end time");
    }

    result.success = exit_code == 0;
    result.time_seconds = elapsed_seconds(&start_time, &end_time);

    if (write_metrics(metrics_path, run_id, snapshot_dir, output_dir, &result) != 0) {
        fail("unable to write metrics");
    }

    if (result.success) {
        printf("Temple run %s succeeded.\n", run_id);
        printf("Snapshot: %s\n", snapshot_dir);
        printf("Output: %s\n", output_dir);
        return 0;
    }

    fprintf(stderr, "Temple run %s failed.\n", run_id);
    fprintf(stderr, "Inspect %s\n", build_log_path);
    return 1;
}
