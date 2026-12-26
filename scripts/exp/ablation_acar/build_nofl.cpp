#include "builder.h"
#include "component.h"
#include <algorithm>
#include <cmath>
#include <iostream>

namespace stkq::acar
{
class ComponentDEGPruneHeuristic : public stkq::ComponentDEGPruneHeuristic
{
  public:
    using stkq::ComponentDEGPruneHeuristic::ComponentDEGPruneHeuristic;
    void PruneInnerOPT_nofl(std::vector<DEGNNDescentNeighbor> &, unsigned, std::vector<Index::DEGNeighbor> &, int,
                            int);
};

class ComponentInitDEG : public ComponentInit
{
  public:
    using ComponentInit::ComponentInit;
    void InitInner() override;

  private:
    void SetConfigs();
    void EntryInner();
    void BuildByIncrementInsert();
    void UpdateEnterpointSet(Index::DEGNode *);
    void InsertNode(Index::DEGNode *, Index::VisitedList *, int);
    void SearchAtLayer(Index::DEGNode *, Index::VisitedList *, std::vector<DEGNNDescentNeighbor> &, int = -1);
    void Link(Index::DEGNode *, Index::DEGNode *, int, float, float, int);
};

// Apply angular pruning against all accepted neighbors from the first layer onward.
void ComponentDEGPruneHeuristic::PruneInnerOPT_nofl(std::vector<DEGNNDescentNeighbor> &pool, unsigned int range,
                                               std::vector<Index::DEGNeighbor> &cut_graph_, int angle, int tid)
{
    if (angle != 10)
        throw std::invalid_argument("Expected 10 degrees");
    constexpr float costh = 0.9848077530122080f;
    auto judge_dominate = [](const std::pair<float, float> &a, const std::pair<float, float> &b,
                             const float ccos) -> bool {
        float ax = a.first, ay = a.second;
        float bx = b.first, by = b.second;
        float dot = ax * bx + ay * by;
        float norm_a = std::sqrt(ax * ax + ay * ay);
        float norm_b = std::sqrt(bx * bx + by * by);
        if (norm_a == 0.0f || norm_b == 0.0f)
            return false;
        float cos_theta = dot / (norm_a * norm_b);
        return cos_theta >= ccos;
    };
    std::vector<Index::DEGNeighbor> picked;
    Index::skyline_queue queue;
    sort(pool.begin(), pool.end());
    queue.init_queue(pool);
    pool.swap(queue.pool);
    int iter = 0;
    int visited_layer = 0;
    while (picked.size() < range && iter < pool.size())
    {
        std::vector<DEGNNDescentNeighbor> candidate;
        while (iter < pool.size())
        {
            if (pool[iter].layer_ == visited_layer)
            {
                candidate.emplace_back(pool[iter]);
            }
            else
            {
                break;
            }
            iter++;
        }
        for (int i = 0; i < candidate.size(); i++)
        {
            std::vector<std::pair<float, float>> prune_range;
            float cur_geo_dist = candidate[i].geo_distance_;
            float cur_emb_dist = candidate[i].emb_distance_;
            for (size_t j = 0; j < picked.size(); j++)
            {
                float exist_e_dist = picked[j].emb_distance_;
                float exist_s_dist = picked[j].geo_distance_;
                if (!judge_dominate(std::make_pair(exist_s_dist, exist_e_dist),
                                    std::make_pair(cur_geo_dist, cur_emb_dist), costh))
                {
                    continue;
                }
                const std::vector<std::pair<float, float>> &picked_use_range = picked[j].available_range;
                float xq_e_dist = index->get_E_Dist()->compare(
                    index->getBaseEmbData() + (size_t)picked[j].id_ * index->getBaseEmbDim(),
                    index->getBaseEmbData() + (size_t)candidate[i].id_ * index->getBaseEmbDim(),
                    index->getBaseEmbDim());
                float xq_s_dist = index->get_S_Dist()->compare(
                    index->getBaseLocData() + (size_t)picked[j].id_ * index->getBaseLocDim(),
                    index->getBaseLocData() + (size_t)candidate[i].id_ * index->getBaseLocDim(),
                    index->getBaseLocDim());
                if (tid != -1)
                    index->cmp_counts[tid + 1] += 2;
                float diff1 = exist_e_dist - cur_emb_dist + cur_geo_dist - exist_s_dist;
                float diff2 = cur_geo_dist - exist_s_dist;
                std::pair<float, float> tmp_prune_range_1;
                if (diff1 > 0 && diff2 > 0)
                {
                    tmp_prune_range_1 = std::make_pair(0.0f, std::min(diff2 / diff1, 1.0f));
                }
                else if (diff1 < 0 && diff2 < 0)
                {
                    tmp_prune_range_1 = std::make_pair(std::min(diff2 / diff1, 1.0f), 1.0f);
                }
                else if (diff1 < 0 && diff2 > 0)
                {
                    tmp_prune_range_1 = {0.0f, 1.0f};
                }
                else if (diff1 > 0 && diff2 < 0)
                {
                    tmp_prune_range_1 = {0.0f, 0.0f};
                }
                float diff3 = xq_e_dist - cur_emb_dist + cur_geo_dist - xq_s_dist;
                float diff4 = cur_geo_dist - xq_s_dist;
                std::pair<float, float> tmp_prune_range_2;
                if (diff3 > 0 && diff4 > 0)
                {
                    tmp_prune_range_2 = std::make_pair(0.0f, std::min(1.0f, diff4 / diff3));
                }
                else if (diff3 < 0 && diff4 < 0)
                {
                    tmp_prune_range_2 = std::make_pair(std::min(diff4 / diff3, 1.0f), 1.0f);
                }
                else if (diff3 < 0 && diff4 > 0)
                {
                    tmp_prune_range_2 = {0.0f, 1.0f};
                }
                else if (diff3 > 0 && diff4 < 0)
                {
                    tmp_prune_range_2 = {0.0f, 0.0f};
                }
                std::pair<float, float> tmp_prune_range;
                tmp_prune_range.first = std::max(tmp_prune_range_1.first, tmp_prune_range_2.first);
                tmp_prune_range.second = std::min(tmp_prune_range_1.second, tmp_prune_range_2.second);
                if (tmp_prune_range.second > tmp_prune_range.first)
                {
                    intersection(picked_use_range, tmp_prune_range, prune_range);
                }
                else
                {
                    continue;
                }
            }
            prune_range = mergeIntervals(prune_range);
            std::vector<std::pair<float, float>> after_pruned_use_range;
            get_use_range(prune_range, after_pruned_use_range);
            float threshold = 0.1;
            float use_size = 0;
            for (int j = 0; j < after_pruned_use_range.size(); j++)
            {
                use_size = use_size + after_pruned_use_range[j].second - after_pruned_use_range[j].first;
            }
            if (use_size >= threshold)
            {
                picked.push_back(Index::DEGNeighbor(candidate[i].id_, candidate[i].emb_distance_,
                                                    candidate[i].geo_distance_, after_pruned_use_range,
                                                    visited_layer));
            }
        }
        visited_layer++;
        if (picked.size() >= range)
            break;
    }
    if (picked.size() > range)
        picked.resize(range);
    cut_graph_.swap(picked);
}
void ComponentInitDEG::InitInner()
{
    SetConfigs();
    BuildByIncrementInsert();
    std::cout << "index is built over" << std::endl;
}
void ComponentInitDEG::SetConfigs()
{
    index->max_m_ = index->getParam().get<unsigned>("max_m");
    index->m_ = index->max_m_;
    index->ef_construction_ = index->getParam().get<unsigned>("ef_construction");
    index->n_threads_ = index->getParam().get<unsigned>("n_threads");
    index->angle = index->getParam().get<int>("angle", 10);
    index->cmp_counts.assign(index->n_threads_ + 1, 0);
    index->mult = index->getParam().get<int>("mult");
    index->level_mult_ = index->mult > 0 ? index->mult : (1 / log(1.0 * index->max_m_));
}
void ComponentInitDEG::EntryInner()
{
    for (unsigned j = 0; j < index->getBaseEmbDim(); j++)
        index->emb_center[j] = 0;
    for (unsigned i = 0; i < index->getBaseLen(); i++)
    {
        for (unsigned j = 0; j < index->getBaseEmbDim(); j++)
        {
            index->emb_center[j] += index->getBaseEmbData()[static_cast<size_t>(i) * index->getBaseEmbDim() + j];
        }
    }
    for (unsigned j = 0; j < index->getBaseEmbDim(); j++)
    {
        index->emb_center[j] /= index->getBaseLen();
    }
    for (unsigned j = 0; j < index->getBaseLocDim(); j++)
        index->loc_center[j] = 0;
    for (unsigned i = 0; i < index->getBaseLen(); i++)
    {
        for (unsigned j = 0; j < index->getBaseLocDim(); j++)
        {
            index->loc_center[j] += index->getBaseLocData()[static_cast<size_t>(i) * index->getBaseLocDim() + j];
        }
    }
    for (unsigned j = 0; j < index->getBaseLocDim(); j++)
    {
        index->loc_center[j] /= index->getBaseLen();
    }
}
void ComponentInitDEG::BuildByIncrementInsert()
{
    index->DEG_nodes_.resize(index->getBaseLen());
    int level = 0;
    Index::DEGNode *first = new Index::DEGNode(0, index->max_m_);
    index->DEG_nodes_[0] = first;
    index->DEG_enterpoints.push_back(first);
    index->emb_center = new float[index->getBaseEmbDim()];
    index->loc_center = new float[index->getBaseLocDim()];
    EntryInner();
    index->max_level_ = level;
#pragma omp parallel
    {
        int tid = omp_get_thread_num();
        auto *visited_list = new Index::VisitedList(index->getBaseLen());
#pragma omp for schedule(dynamic, 128)
        for (size_t i = 1; i < index->getBaseLen(); ++i)
        {
            auto *qnode = new Index::DEGNode(i, index->max_m_);
            index->DEG_nodes_[i] = qnode;
            InsertNode(qnode, visited_list, tid);
            if (i % 100000 == 0)
                std::cout << "inserted " << qnode->GetFriends().size() << " " << i << " / " << index->getBaseLen()
                          << " = " << int(float(i * 1.0 / index->getBaseLen()) * 100) << "%" << std::endl;
        }
        delete visited_list;
    }
    long long cmp_count = 0;
    for (int i = 0; i < index->cmp_counts.size(); i++)
        cmp_count += index->cmp_counts[i];
    std::cout << "Build CMP_Count: " << cmp_count << std::endl;
}
void ComponentInitDEG::UpdateEnterpointSet(Index::DEGNode *qnode)
{
    float e_d =
        index->get_E_Dist()->compare(index->getBaseEmbData() + (size_t)qnode->GetId() * index->getBaseEmbDim(),
                                     index->emb_center, index->getBaseEmbDim());
    float s_d =
        index->get_S_Dist()->compare(index->getBaseLocData() + (size_t)qnode->GetId() * index->getBaseLocDim(),
                                     index->loc_center, index->getBaseLocDim());
    {
        std::unique_lock<std::mutex> enterpoint_lock(index->enterpoint_mutex);
        index->DEG_enterpoints_skyeline.push_back(DEGNNDescentNeighbor(qnode->GetId(), e_d, s_d, true, 0));
        sort(index->DEG_enterpoints_skyeline.begin(), index->DEG_enterpoints_skyeline.end());
        float max_emb_dis = 0;
        std::vector<DEGNNDescentNeighbor> skyline;
        for (auto it = index->DEG_enterpoints_skyeline.rbegin(); it != index->DEG_enterpoints_skyeline.rend();
             ++it)
        {
            if (it->emb_distance_ > max_emb_dis)
            {
                skyline.push_back(*it);
                max_emb_dis = it->emb_distance_;
            }
        }
        index->DEG_enterpoints_skyeline.swap(skyline);
        index->DEG_enterpoints.clear();
        for (int i = 0; i < index->DEG_enterpoints_skyeline.size(); i++)
        {
            index->DEG_enterpoints.push_back(index->DEG_nodes_[index->DEG_enterpoints_skyeline[i].id_]);
        }
    }
}
void ComponentInitDEG::InsertNode(Index::DEGNode *qnode, Index::VisitedList *visited_list, int tid)
{
    std::vector<DEGNNDescentNeighbor> pool;
    SearchAtLayer(qnode, visited_list, pool);
    ComponentDEGPruneHeuristic pruning(index);
    std::vector<Index::DEGNeighbor> result;
    pruning.PruneInnerOPT_nofl(pool, index->max_m_, result, index->angle, tid);
    for (size_t j = 0; j < result.size(); j++)
    {
        auto *neighbor = index->DEG_nodes_[result[j].id_];
        Link(neighbor, qnode, 0, result[j].emb_distance_, result[j].geo_distance_, tid);
    }
    qnode->SetFriends(result);
    UpdateEnterpointSet(qnode);
}
void ComponentInitDEG::SearchAtLayer(Index::DEGNode *qnode, Index::VisitedList *visited_list,
                                     std::vector<DEGNNDescentNeighbor> &pool, int tid)
{
    visited_list->Reset();
    unsigned ef_construction = index->ef_construction_;
    unsigned query = qnode->GetId();
    std::unique_lock<std::mutex> enterpoint_lock(index->enterpoint_mutex, std::defer_lock);
    enterpoint_lock.lock();
    for (int i = 0; i < index->DEG_enterpoints.size(); i++)
    {
        auto &enterpoint = index->DEG_enterpoints[i];
        unsigned enterpoint_id = enterpoint->GetId();
        float e_d = index->get_E_Dist()->compare(
            index->getBaseEmbData() + (size_t)query * index->getBaseEmbDim(),
            index->getBaseEmbData() + (size_t)enterpoint_id * index->getBaseEmbDim(), index->getBaseEmbDim());
        float s_d = index->get_S_Dist()->compare(
            index->getBaseLocData() + (size_t)query * index->getBaseLocDim(),
            index->getBaseLocData() + (size_t)enterpoint_id * index->getBaseLocDim(), index->getBaseLocDim());
        if (tid != -1)
            index->cmp_counts[tid] += 2;
        pool.emplace_back(enterpoint_id, e_d, s_d, true, 0);
        visited_list->MarkAsVisited(enterpoint_id);
    }
    enterpoint_lock.unlock();
    sort(pool.begin(), pool.end());
    auto queue = Index::skyline_queue(ef_construction);
    queue.init_queue(pool);
    int k = 0;
    int l = 0;
    while (k < queue.pool.size())
    {
        while (queue.pool[k].layer_ == l)
        {
            if (queue.pool[k].flag)
            {
                queue.pool[k].flag = false;
                unsigned n = queue.pool[k].id_;
                Index::DEGNode *candidate_node = index->DEG_nodes_[n];
                std::unique_lock<std::mutex> lock(candidate_node->GetAccessGuard());
                const std::vector<Index::DEGNeighbor> &neighbors = candidate_node->GetFriends();
                for (unsigned m = 0; m < neighbors.size(); ++m)
                {
                    unsigned id = neighbors[m].id_;
                    if (visited_list->NotVisited(id))
                    {
                        visited_list->MarkAsVisited(id);
                        float e_d = index->get_E_Dist()->compare(
                            index->getBaseEmbData() + (size_t)id * index->getBaseEmbDim(),
                            index->getBaseEmbData() + (size_t)query * index->getBaseEmbDim(),
                            index->getBaseEmbDim());
                        float s_d = index->get_S_Dist()->compare(
                            index->getBaseLocData() + (size_t)id * index->getBaseLocDim(),
                            index->getBaseLocData() + (size_t)query * index->getBaseLocDim(),
                            index->getBaseLocDim());
                        if (tid != -1)
                            index->cmp_counts[tid] += 2;
                        queue.pool.emplace_back(id, e_d, s_d, true, -1);
                    }
                }
            }
            k++;
            if (k >= queue.pool.size())
            {
                break;
            }
        }
        int nk = 0;
        queue.updateNeighbor(nk);
        k = nk;
        if (k < queue.pool.size())
        {
            l = queue.pool[k].layer_;
        }
    }
    pool.swap(queue.pool);
}
void ComponentInitDEG::Link(Index::DEGNode *source, Index::DEGNode *target, int level, float e_dist, float s_dist,
                            int tid)
{
    std::unique_lock<std::mutex> lock(source->GetAccessGuard());
    std::vector<Index::DEGNeighbor> &neighbors = source->GetFriends();
    std::vector<DEGNNDescentNeighbor> tempres;
    std::vector<Index::DEGNeighbor> result;
    tempres.emplace_back(DEGNNDescentNeighbor(target->GetId(), e_dist, s_dist, true, -1));
    for (const auto &neighbor : neighbors)
    {
        tempres.emplace_back(
            DEGNNDescentNeighbor(neighbor.id_, neighbor.emb_distance_, neighbor.geo_distance_, true, -1));
    }
    neighbors.clear();
    ComponentDEGPruneHeuristic pruning(index);
    pruning.PruneInnerOPT_nofl(tempres, index->max_m_, result, index->angle, tid);
    source->SetFriends(result);
}
} // namespace stkq::acar
int main(int argc, char **argv)
{
    if (argc != 4)
    {
        std::cerr << "Usage: build_nofl base_img base_text output_index\n";
        return 1;
    }
    stkq::Parameters params;
    params.set<std::string>("exc_type", "build");
    params.set<unsigned>("max_m", 40);
    params.set<unsigned>("ef_construction", 200);
    params.set<unsigned>("n_threads", 32);
    params.set<int>("angle", 10);
    params.set<int>("mult", -1);
    stkq::IndexBuilder builder(32, 1, 1);
    char empty[] = "";
    builder.load(argv[1], argv[2], empty, empty, empty, empty, params);
    builder.set_begin_time();
    stkq::acar::ComponentInitDEG init(builder.final_index_);
    init.InitInner();
    builder.set_end_time();
    builder.save_graph(stkq::TYPE::INDEX_DEG, argv[3]);
    std::cout << "Build cost: " << builder.GetBuildTime().count() << "s\n";
}
