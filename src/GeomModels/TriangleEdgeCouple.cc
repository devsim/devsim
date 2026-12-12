/***
DEVSIM
Copyright 2013 DEVSIM LLC

SPDX-License-Identifier: Apache-2.0
***/

#include "TriangleEdgeCouple.hh"
#include "Region.hh"
#include "dsAssert.hh"
#include "Vector.hh"
#include "Triangle.hh"
#include "Edge.hh"
#include "Node.hh"
#include "GlobalData.hh"
#include "ObjectHolder.hh"
#include "OutputStream.hh"
#include <algorithm>

template <typename DoubleType>
TriangleEdgeCouple<DoubleType>::TriangleEdgeCouple(RegionPtr rp) :
TriangleEdgeModel("ElementEdgeCouple", rp, TriangleEdgeModel::DisplayType::SCALAR)
{
}

template <typename DoubleType>
void TriangleEdgeCouple<DoubleType>::derived_init()
{
}

template <typename DoubleType>
void TriangleEdgeCouple<DoubleType>::calcTriangleEdgeScalarValues() const
{
  const Region &region = GetRegion();

  const size_t dimension=region.GetDimension();

  dsAssert(dimension == 2, "UNEXPECTED");

  // TODO: this needs to be common to both the triangle and tetrahedron element edge couple models
  bool signed_element_edge_couple = false;
  {
    GlobalData &ginst = GlobalData::GetInstance();
    GlobalData::DBEntry_t aent = ginst.GetDBEntryOnRegion(&region, "signed_element_edge_couple");
    if(aent.first)
    {
      auto bent = aent.second.GetBoolean();
      if (bent.first)
      {
        signed_element_edge_couple = bent.second;
        if (signed_element_edge_couple)
        {
          std::ostringstream os;
          os << "Device \"" << region.GetDeviceName() <<
             "\" Region \"" << region.GetName()
             << "\" database entry \"signed_element_edge_couple\" is \"True\"\n";
          OutputStream::WriteOut(OutputStream::OutputType::INFO, os.str());
        }
      }
      else
      {
        std::ostringstream os;
        os << "Device \"" << region.GetDeviceName() <<
           "\" Region \"" << region.GetName()
           << "\" database entry \"signed_element_edge_couple\" does not resolve to a boolean value, will be treated as \"False\"\n";
        OutputStream::WriteOut(OutputStream::OutputType::INFO, os.str());
      }
    }
  }

  const ConstTriangleList &el = region.GetTriangleList();
  std::vector<DoubleType> ev(3*el.size());
  size_t negative_count = 0;
  size_t negative_element_count = 0;
  const DoubleType zero = 0.0;
  DoubleType minvalue = 0.0;
  const static DoubleType one_half = 0.5;

  const auto &edge_list = GetRegion().GetEdgeList();
  std::vector<DoubleType> edge_lengths(edge_list.size());
  for (size_t i = 0; i < edge_list.size(); ++i)
  {
    const auto &edge = edge_list[i];
    auto length = ConvertPosition<DoubleType>(edge->GetTail()->Position());
    length -= ConvertPosition<DoubleType>(edge->GetHead()->Position());
    edge_lengths[i] = length.magnitude();
  }

  const auto &ttelist = GetRegion().GetTriangleToEdgeList();

  DoubleType unsignedTotalVolume{};
  DoubleType signedTotalVolume{};
  DoubleType totalVolume{};
  DoubleType edgeVolume{};
  using std::abs;
  for (size_t i = 0; i < el.size(); ++i)
  {
    const auto &triangle = el[i];

    const std::array<DoubleType, 3> &v = calcTriangleEdgeCouple(triangle);

    const auto &edge_indices = ttelist[triangle->GetIndex()];

    for (size_t j = 0; j < 3; ++j)
    {
      edgeVolume = v[j] * edge_lengths[edge_indices[j]->GetIndex()];
      signedTotalVolume += edgeVolume;
      unsignedTotalVolume += abs(edgeVolume);
    }
    totalVolume += GetVolume<DoubleType>(*triangle);

    const size_t indexi = 3*i;
    bool element_has_negative = false;
    std::transform(v.begin(), v.end(), ev.begin() + indexi,
      [&signed_element_edge_couple, &negative_count, &element_has_negative, &minvalue, zero](DoubleType value)
      {
        if (value < zero)
        {
          ++negative_count;
          element_has_negative = true;
          minvalue = std::min(minvalue, value);
          return signed_element_edge_couple ? value : -value;
        }
        return value;
      });
    if (element_has_negative)
    {
      ++negative_element_count;
    }
  }
  signedTotalVolume *= one_half;
  unsignedTotalVolume *= one_half;

  if (negative_count > 0)
  {
    std::ostringstream os;
    os << "Device \"" << region.GetDeviceName() << "\" Region \"" << region.GetName()
       << "\" has " << negative_count << " negative \"ElementEdgeCouple\" values in "
       << negative_element_count << " out of " << el.size() << " triangle elements with a minimum length of " << minvalue;
    if (!signed_element_edge_couple)
    {
      os << ", values converted to unsigned magnitudes. Set the parameter \"signed_element_edge_couple\" to \"True\" to preserve the sign";
    }
    os << "\n";
    OutputStream::WriteOut(OutputStream::OutputType::INFO, os.str());
  }
  {
    std::ostringstream os;
    os << "Device \"" << region.GetDeviceName() << "\" Region \"" << region.GetName()
      << " signed total volume: " << signedTotalVolume
      << " unsigned total volume: " << unsignedTotalVolume
      << " total volume: " << totalVolume
      << " signed_element_edge_couple: " << (signed_element_edge_couple ? "True" : "False")
      << "\n";

    OutputStream::WriteOut(OutputStream::OutputType::INFO, os.str());
  }
  SetValues(ev);
}

template <typename DoubleType>
std::array<DoubleType, 3> TriangleEdgeCouple<DoubleType>::calcTriangleEdgeCouple(ConstTrianglePtr tp) const
{
    const Triangle &triangle = *tp;
    const std::vector<Vector<DoubleType>> &centers = GetRegion().template GetTriangleCenters<DoubleType>();

    const Region::TriangleToConstEdgeList_t &ttelist = GetRegion().GetTriangleToEdgeList();
    size_t tindex = triangle.GetIndex();
    const ConstEdgeList &edgeList = ttelist[tindex];

    // per comment for void Region::CreateTriangleToEdgeList()
    // the nodes on a triangle are directly opposite the corresponding edge
    const auto &nodes = triangle.GetNodeList();

    const Vector<DoubleType> &vc = centers[triangle.GetIndex()];

    DoubleType ec[3];

    const static DoubleType zero = 0.0;
    const static DoubleType one_half = 0.5;

    for (size_t i = 0; i < 3; ++i)
    {
      const Edge &edge = *edgeList[i];

      const auto &h0 = edge.GetHead()->Position();
      const auto &h1 = edge.GetTail()->Position();

      Vector<DoubleType> vop = -ConvertPosition<DoubleType>(nodes[i]->Position());


      // This is the vector from the triangle center to the midpoint of the
      // edge and should be equivalent to doing the cross product
      Vector<DoubleType> vm = ConvertPosition<DoubleType>(h0);
      vm += ConvertPosition<DoubleType>(h1);
      vm *= one_half;
      vop += vm; // vector from opposite node to edge midpoint
      vm -= vc; // vector from triangle center to edge midpoint

      if (vop.dot_prod(vm) < zero)
      {
        ec[i] = -vm.magnitude();
      }
      else
      {
        ec[i] = vm.magnitude();
      }
    }

    return {ec[0], ec[1], ec[2]};
}

template <typename DoubleType>
void TriangleEdgeCouple<DoubleType>::Serialize(std::ostream &of) const
{
  SerializeBuiltIn(of);
}

template class TriangleEdgeCouple<double>;
#ifdef DEVSIM_EXTENDED_PRECISION
#include "Float128.hh"
template class TriangleEdgeCouple<float128>;
#endif

