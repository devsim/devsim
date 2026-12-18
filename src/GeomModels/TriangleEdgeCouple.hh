/***
DEVSIM
Copyright 2013 DEVSIM LLC

SPDX-License-Identifier: Apache-2.0
***/

#ifndef TRIANGLE_EDGE_COUPLE_HH
#define TRIANGLE_EDGE_COUPLE_HH

#include "TriangleEdgeModel.hh"
#include <array>

template <typename T>
class Vector;

// Coupling length
template <typename DoubleType>
class TriangleEdgeCouple : public TriangleEdgeModel {
    public:
        void Serialize(std::ostream &) const;

    private:
        friend class dsModelFactory<TriangleEdgeCouple>;
        explicit TriangleEdgeCouple(RegionPtr);

        void derived_init();

        TriangleEdgeCouple();
        TriangleEdgeCouple(const TriangleEdgeCouple &);
        TriangleEdgeCouple &operator=(const TriangleEdgeCouple &);
        std::array<DoubleType, 3> calcTriangleEdgeCouple(ConstTrianglePtr) const;
        void calcTriangleEdgeScalarValues() const;
};
#endif
