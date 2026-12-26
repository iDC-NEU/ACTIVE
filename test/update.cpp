#include <builder.h>
#include <set_para.h>
#include <iostream>
#include <string>
#include <vector>
#include <sstream>
#include <cmath>

#include "parameters.h"
#include "policy.h"
#include "update_method.h"

//////////////////////////////////////////////////////////////
// split helper
//////////////////////////////////////////////////////////////

static std::vector<std::string>
split(const std::string &s, char delim)
{
    std::vector<std::string> result;
    std::stringstream ss(s);
    std::string item;

    while (std::getline(ss, item, delim))
        result.emplace_back(std::move(item));

    return result;
}

//////////////////////////////////////////////////////////////
// Multi-round DEG update
//////////////////////////////////////////////////////////////

void DEG(stkq::Parameters &parameters)
{
    unsigned num_threads = parameters.get<unsigned>("n_threads");

    std::string base_emb_path = parameters.get<std::string>("base_emb_path");
    std::string base_loc_path = parameters.get<std::string>("base_loc_path");
    std::string graph_file = parameters.get<std::string>("graph_file");

    //////////////////////////////////////////////////////////
    // 解析 trace CSV
    //////////////////////////////////////////////////////////

    auto trace_csv =
        parameters.get<std::string>("trace_files");

    auto gt_csv =
        parameters.get<std::string>("gt_files");
    auto gt_files =
        split(gt_csv, ',');

    auto trace_files =
        split(trace_csv, ',');

    unsigned id_flag =
        parameters.get<unsigned>("id_flag");

    //////////////////////////////////////////////////////////
    // RAII Builder
    //////////////////////////////////////////////////////////

    stkq::IndexBuilder builder(
        num_threads,
        parameters.get<float>("max_emb_distance"),
        parameters.get<float>("max_spatial_distance"));

    //////////////////////////////////////////////////////////
    // LOAD ONCE
    //////////////////////////////////////////////////////////

    builder.load(
        const_cast<char *>(base_emb_path.c_str()),
        const_cast<char *>(base_loc_path.c_str()),
        nullptr, nullptr, nullptr, nullptr,
        parameters,
        false,
        true);

    builder.peak_memory_footprint();

    builder.load_graph(
        stkq::TYPE::INDEX_DEG,
        const_cast<char *>(graph_file.c_str()),
        parameters);

    builder.peak_memory_footprint();

    std::cout << "\n====================================\n"
              << (id_flag == 2 ? " Sliding Update Start\n" : " Multi-Round Streaming Delete Start\n")
              << " Total Rounds: "
              << trace_files.size()
              << "\n====================================\n";

    //////////////////////////////////////////////////////////
    // MULTI ROUND UPDATE
    //////////////////////////////////////////////////////////

    for (size_t r = 0; r < trace_files.size(); ++r)
    {
        std::cout << "\n=========== ROUND "
                  << r
                  << " ===========" << std::endl;

        parameters.set<std::string>(
            "trace_path",
            trace_files[r]);
        std::string trace_path = parameters.get<std::string>("trace_path");
        builder.load_trace_(&trace_path[0], id_flag, parameters);

        parameters.set<std::string>(
            "query_gt",
            gt_files[r]);
        std::string query_gt = parameters.get<std::string>("query_gt");
        std::cout << "Start Loading Ground Truth:"
                  << query_gt << std::endl;
        builder.load_gt_(&query_gt[0], parameters);

        parameters.set<unsigned>("current_rounds", r);

        std::cout << "Start Search( " << r << " iter)" << std::endl;
        builder.search(stkq::TYPE::SEARCH_ENTRY_NONE, stkq::TYPE::ROUTER_DEG, stkq::TYPE::L_UPDATE_ASCEND, parameters);
        std::cout << std::endl;

        builder.update(
            stkq::UPDATE_DEG,
            id_flag,
            parameters);

        // builder.update_graph(parameters);
        auto fut = builder.update_graph_async(parameters);
        if (id_flag == 2)
        {
            fut.get();
            if (builder.active_nodes != builder.final_index_->getBaseLen() / 2)
                throw std::runtime_error("Sliding update changed the live window size");
        }
        else
        {
            while (!builder.final_index_->is_search_graph_finished.load(std::memory_order_acquire))
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        builder.final_index_->is_search_graph_finished.store(false, std::memory_order_release);
        std::cout << "search graph update over!" << std::endl;
        int an = builder.average_neighbor_size;
        int acn = builder.active_nodes;
        if (acn != 0)
            std::cout << "average_neighbor_size: " << an / acn << std::endl;
        std::cout << "active_nodes: " << acn << std::endl;
    }

    parameters.set<std::string>(
        "query_gt",
        gt_files[trace_files.size()]);
    std::string query_gt = parameters.get<std::string>("query_gt");
    std::cout << "Start Loading Ground Truth:"
              << query_gt << std::endl;
    builder.load_gt_(&query_gt[0], parameters);

    std::cout << "Start Search( " << trace_files.size() << " iter)" << std::endl;
    builder.search(stkq::TYPE::SEARCH_ENTRY_NONE, stkq::TYPE::ROUTER_DEG, stkq::TYPE::L_UPDATE_ASCEND, parameters);

    // builder.search(stkq::TYPE::SEARCH_ENTRY_NONE, stkq::TYPE::ROUTER_DEG, stkq::TYPE::L_SEARCH_ASCEND, parameters);
    std::cout << std::endl;

    //////////////////////////////////////////////////////////
    // SAVE ONCE
    //////////////////////////////////////////////////////////
    //////////////////////////////////////////////////////////

    // const std::string save_path =
    //     graph_file + "_final";

    // std::cout << "\nSaving final graph:\n"
    //           << save_path << std::endl;

    // builder.save_graph(
    //     stkq::TYPE::INDEX_DEG,
    //     const_cast<char *>(save_path.c_str()));

    // builder.peak_memory_footprint();
}

//////////////////////////////////////////////////////////////
// MAIN
//////////////////////////////////////////////////////////////

int main(int argc, char **argv)
{
    /**
     * ./update_multi
     * graph
     * base_emb
     * base_loc
     * trace1 trace2 ...
     * ef
     * max_edges
     * threads
     * id_flag
     */

    std::string update_method = "active";
    double cl_1 = 1.0 / 3.0;
    double cl_2 = 0.5;
    try
    {
        while (argc >= 3)
        {
            const std::string option = argv[argc - 2];
            if (option == "--update-method")
                update_method = argv[argc - 1];
            else if (option == "--cl-1" || option == "--cl-2")
            {
                const std::string text = argv[argc - 1];
                size_t consumed = 0;
                const double value = std::stod(text, &consumed);
                if (consumed != text.size())
                    throw std::invalid_argument("Invalid CL value");
                if (option == "--cl-1") cl_1 = value;
                else cl_2 = value;
            }
            else if (option.rfind("--", 0) == 0)
                throw std::invalid_argument("Unknown option " + option);
            else break;
            argc -= 2;
        }
        stkq::parse_update_method(update_method);
        if (!std::isfinite(cl_1) || !std::isfinite(cl_2) ||
            cl_1 < 0 || cl_2 > 1 || cl_1 > cl_2)
            throw std::invalid_argument("Require finite 0 <= cl_1 <= cl_2 <= 1");
    }
    catch (const std::exception &error)
    {
        std::cerr << error.what() << std::endl;
        return 1;
    }
    if (argc < 17 || (argc - 15) % 2 != 0)
    {
        std::cerr << "Usage: " << argv[0]
                  << " graph base1 base2 trace... gt... ef max_edges threads id_flag"
                  << " L K angle alpha query1 query2"
                  << " [--update-method active|deg|deg_freshdiskann]"
                  << " [--cl-1 value] [--cl-2 value]" << std::endl;
        return 1;
    }
    std::cout << "Argc Num: " << argc << std::endl;

    constexpr int tail = 10;

    int num_traces = (argc - 5 - tail) / 2;
    int num_gt = num_traces + 1;

    if (num_traces <= 0)
    {
        std::cerr << "ERROR: No trace files provided.\n";
        return -1;
    }

    //////////////////////////////////////////////////////////
    // Trace and ground-truth path lists
    //////////////////////////////////////////////////////////
    //////////////////////////////////////////////////////////

    std::string trace_csv, gt_csv;

    for (int i = 4; i < 4 + num_traces; ++i)
    {
        if (i > 4)
            trace_csv += ",";

        trace_csv += argv[i];
    }
    for (int i = 4 + num_traces; i < 4 + num_traces + num_gt; ++i)
    {
        if (i > 4 + num_traces)
            gt_csv += ",";

        gt_csv += argv[i];
    }
    int offset = 4 + num_traces + num_gt;

    unsigned ef = std::stoul(argv[offset]);
    unsigned max_edges = std::stoul(argv[offset + 1]);
    unsigned threads = std::stoul(argv[offset + 2]);
    unsigned id_flag = std::stoul(argv[offset + 3]);
    unsigned L = std::stoul(argv[offset + 4]);
    unsigned K = std::stoul(argv[offset + 5]);
    int angle = std::stoul(argv[offset + 6]);
    std::string query_alpha = argv[offset + 7];
    std::string query_emb = argv[offset + 8];
    std::string query_loc = argv[offset + 9];

    std::cout << "Init Angle: " << angle << std::endl;
    //////////////////////////////////////////////////////////
    // Parameters
    //////////////////////////////////////////////////////////

    stkq::Parameters parameters;
    parameters.set<std::string>("update_method", update_method);
    parameters.set<float>("delta_1", static_cast<float>(1.0 - cl_1));
    parameters.set<float>("delta_2", static_cast<float>(1.0 - cl_2));
    std::cout << "CL_1 " << cl_1 << ", CL_2 " << cl_2 << std::endl;

    parameters.set<std::string>("exc_type", "update");
    parameters.set<unsigned>("update_rounds", num_traces);
    parameters.set<int>("angle", angle);
    // std::cout << "Total update rounds: " << num_traces << std::endl;
    parameters.set<float>("max_spatial_distance", 1);
    parameters.set<float>("max_emb_distance", 1);

    parameters.set<std::string>("graph_file", argv[1]);
    parameters.set<std::string>("base_emb_path", argv[2]);
    parameters.set<std::string>("base_loc_path", argv[3]);

    parameters.set<unsigned>("n_threads", threads);
    parameters.set<unsigned>("max_m", max_edges);
    parameters.set<unsigned>("ef_construction", ef);
    parameters.set<unsigned>("id_flag", id_flag);
    parameters.set<unsigned>("argc", argc);
    parameters.set<unsigned>("L", L);
    parameters.set<unsigned>("K", K);
    parameters.set<std::string>("query_alpha", query_alpha);
    parameters.set<std::string>("query_emb", query_emb);
    parameters.set<std::string>("query_loc", query_loc);

    parameters.set<std::string>(
        "trace_files",
        trace_csv);

    parameters.set<std::string>(
        "gt_files",
        gt_csv);

    //////////////////////////////////////////////////////////
    // RUN
    //////////////////////////////////////////////////////////

    try
    {
        DEG(parameters);
    }
    catch (const std::exception &error)
    {
        std::cerr << "Update failed: " << error.what() << std::endl;
        return 1;
    }

    return 0;
}