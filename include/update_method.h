#ifndef STKQ_UPDATE_METHOD_H
#define STKQ_UPDATE_METHOD_H

#include <stdexcept>
#include <string>

namespace stkq
{
    enum class UpdateMethod { Active, Deg, DegFreshDiskann };

    inline UpdateMethod parse_update_method(const std::string &name)
    {
        if (name == "active") return UpdateMethod::Active;
        if (name == "deg") return UpdateMethod::Deg;
        if (name == "deg_freshdiskann") return UpdateMethod::DegFreshDiskann;
        throw std::invalid_argument("Expected update method active, deg, or deg_freshdiskann");
    }
}

#endif
