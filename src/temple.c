#define _POSIX_C_SOURCE 200809L

#include <ctype.h>
#include <errno.h>
#include <limits.h>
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
