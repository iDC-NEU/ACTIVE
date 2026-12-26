#include "builder.h"
#include "update_method.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <latch>
#include <limits>
#include <random>
#include <stdexcept>
#include <thread>

namespace
{
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;

struct Sample
{
    Clock::time_point started;
    Clock::time_point finished;
};

unsigned unsigned_arg(const std::string &value)
{
    if (value.empty() || value.find_first_not_of("0123456789") != std::string::npos)
        throw std::invalid_argument("Expected an unsigned integer: " + value);
    const auto parsed = std::stoul(value);
    if (parsed > std::numeric_limits<unsigned>::max())
        throw std::invalid_argument("Integer out of range: " + value);
    return static_cast<unsigned>(parsed);
}

double decimal_arg(const std::string &value)
{
    size_t used = 0;
    const double parsed = std::stod(value, &used);
    if (used != value.size() || !std::isfinite(parsed))
        throw std::invalid_argument("Expected a finite number: " + value);
    return parsed;
}

void write_window(std::ostream &out, const char *phase, size_t window, double elapsed,
                  std::vector<double> &milliseconds)
{
    out << phase << ',' << window << ',' << elapsed;
    std::sort(milliseconds.begin(), milliseconds.end());
    for (double quantile : {0.50, 0.95, 0.99})
    {
        out << ',';
        if (!milliseconds.empty())
        {
            const auto rank = static_cast<size_t>(std::ceil(quantile * milliseconds.size()));
            out << milliseconds[rank - 1];
        }
    }
    out << '\n';
}
}

int main(int argc, char **argv)
{
    // Remaining arguments after the fixed configuration are the ordered traces.
    if (argc < 21)
    {
        std::cerr << "Usage: mixed_workload_timeline GRAPH BASE1 BASE2 ALPHA QUERY1 QUERY2 "
                     "CSV EF R THREADS METHOD L K ANGLE SEED DELAY_MS CL_1 CL_2 "
                     "--traces TRACE...\n";
        return 2;
    }

    try
    {
        const unsigned ef = unsigned_arg(argv[8]), r = unsigned_arg(argv[9]);
        const unsigned threads = unsigned_arg(argv[10]);
        const std::string method = argv[11];
        stkq::parse_update_method(method);
        const unsigned l = unsigned_arg(argv[12]), k = unsigned_arg(argv[13]);
        const unsigned angle = unsigned_arg(argv[14]), seed = unsigned_arg(argv[15]);
        const double delay_ms = decimal_arg(argv[16]);
        const double cl1 = decimal_arg(argv[17]), cl2 = decimal_arg(argv[18]);
        if (!ef || !r || threads < 2 || !k || l < k || delay_ms < 0 ||
            cl1 < 0 || cl2 > 1 || cl1 > cl2 || std::string(argv[19]) != "--traces")
            throw std::invalid_argument("Invalid experiment configuration");

        const unsigned update_threads = threads / 2;
        const unsigned query_threads = threads - update_threads;
        stkq::Parameters params;
        params.set<std::string>("exc_type", "update");
        params.set<std::string>("query_alpha", argv[4]);
        params.set<std::string>("query_emb", argv[5]);
        params.set<std::string>("query_loc", argv[6]);
        params.set<std::string>("update_method", method);
        params.set<unsigned>("id_flag", 2);
        params.set<unsigned>("argc", argc);
        params.set<unsigned>("ef_construction", ef);
        params.set<unsigned>("max_m", r);
        params.set<unsigned>("n_threads", update_threads);
        params.set<int>("angle", static_cast<int>(angle));
        params.set<float>("delta_1", static_cast<float>(1.0 - cl1));
        params.set<float>("delta_2", static_cast<float>(1.0 - cl2));

        stkq::IndexBuilder builder(update_threads, 1, 1);
        builder.load(argv[2], argv[3], nullptr, nullptr, nullptr, nullptr, params, false, true);
        builder.load_graph(stkq::TYPE::INDEX_DEG, argv[1], params);
        auto published = builder.make_search_snapshot();
        const unsigned query_count = builder.final_index_->getQueryLen();
        const unsigned base_count = builder.final_index_->getBaseLen();
        if (!query_count || published->entry_points.empty())
            throw std::runtime_error("No queries or initial search entry points");

        std::cout << "Concurrent read-write updates, method " << method
                  << ", update threads " << update_threads
                  << ", query threads " << query_threads << std::endl;
        std::vector<std::vector<Sample>> samples(query_threads);
        std::vector<std::exception_ptr> errors(query_threads);
        std::atomic<bool> worker_failed{false};
        std::latch ready(query_threads);
        std::atomic<bool> start{false};
        std::vector<std::jthread> workers;
        workers.reserve(query_threads);
        for (unsigned id = 0; id < query_threads; ++id)
        {
            workers.emplace_back([&, id](std::stop_token stop) {
                bool announced_ready = false;
                try
                {
                    stkq::Index::VisitedList visited(base_count);
                    std::vector<unsigned> result;
                    std::mt19937 rng(seed + id + 1);
                    std::uniform_int_distribution<unsigned> choose(0, query_count - 1);
                    ready.count_down();
                    announced_ready = true;
                    while (!start.load(std::memory_order_acquire) && !stop.stop_requested())
                        std::this_thread::yield();
                    while (!stop.stop_requested())
                    {
                        const unsigned query = choose(rng);
                        const auto begin = Clock::now();
                        const auto snapshot = std::atomic_load(&published);
                        builder.search_one(query, l, k, *snapshot, visited, result);
                        samples[id].push_back({begin, Clock::now()});
                        if (delay_ms > 0)
                            std::this_thread::sleep_for(std::chrono::duration<double, std::milli>(delay_ms));
                    }
                }
                catch (...)
                {
                    errors[id] = std::current_exception();
                    worker_failed.store(true, std::memory_order_release);
                    if (!announced_ready)
                        ready.count_down();
                }
            });
        }

        ready.wait();
        const auto origin = Clock::now();
        start.store(true, std::memory_order_release);
        std::vector<Sample> update_intervals;
        for (int i = 20; i < argc && !worker_failed.load(std::memory_order_acquire); ++i)
        {
            params.set<unsigned>("current_rounds", i - 20);
            builder.load_trace_(argv[i], 2, params);
            const auto update_started = Clock::now();
            builder.update(stkq::UPDATE_DEG, 2, params, false);
            update_intervals.push_back({update_started, Clock::now()});
            builder.update_graph(params);
            if (builder.active_nodes != base_count / 2)
                throw std::runtime_error("Sliding update changed the live window size");
            std::atomic_store(&published, builder.make_search_snapshot());
        }

        const auto final_start = Clock::now();
        if (!worker_failed.load(std::memory_order_acquire))
            std::this_thread::sleep_until(final_start + 1s);
        const auto final_end = final_start + 1s;
        for (auto &worker : workers)
            worker.request_stop();
        for (auto &worker : workers)
            worker.join();
        for (const auto &error : errors)
            if (error)
                std::rethrow_exception(error);

        const double mixed_seconds = std::chrono::duration<double>(final_start - origin).count();
        std::vector<std::vector<double>> windows(static_cast<size_t>(std::ceil(mixed_seconds)));
        std::vector<double> final_window;
        bool overlapped = false;
        for (const auto &thread_samples : samples)
        {
            auto update = update_intervals.begin();
            for (const auto &sample : thread_samples)
            {
                while (update != update_intervals.end() && update->finished <= sample.started)
                    ++update;
                if (update != update_intervals.end() && sample.finished > update->started)
                    overlapped = true;

                const double ms =
                    std::chrono::duration<double, std::milli>(sample.finished - sample.started).count();
                if (sample.finished < final_start)
                {
                    const double elapsed = std::chrono::duration<double>(sample.finished - origin).count();
                    windows[static_cast<size_t>(elapsed)].push_back(ms);
                }
                else if (sample.started >= final_start && sample.finished <= final_end)
                    final_window.push_back(ms);
            }
        }
        if (!overlapped)
            throw std::runtime_error("No search overlapped an update");
        if (final_window.empty())
            throw std::runtime_error("The final query window contains no completed queries");

        std::ofstream out(argv[7]);
        if (!out)
            throw std::runtime_error("Cannot open the latency CSV");
        out << "phase,window,elapsed_s,p50_ms,p95_ms,p99_ms\n";
        out << std::fixed << std::setprecision(6);
        for (size_t i = 0; i < windows.size(); ++i)
            write_window(out, "concurrent", i + 1, std::min(double(i + 1), mixed_seconds), windows[i]);
        write_window(out, "final", windows.size() + 1, mixed_seconds + 1, final_window);
        out.close();
        if (!out)
            throw std::runtime_error("Cannot write the latency CSV");
    }
    catch (const std::exception &error)
    {
        std::cerr << "Concurrent read-write updates failed: " << error.what() << std::endl;
        return 1;
    }
}
