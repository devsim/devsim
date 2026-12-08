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

  for (size_t i = 0; i < el.size(); ++i)
  {
    const std::array<DoubleType, 3> &v = calcTriangleEdgeCouple(el[i]);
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

    for (size_t i = 0; i < 3; ++i)
    {
      const Edge &edge = *edgeList[i];

      const auto &h0 = edge.GetHead()->Position();
      const auto &h1 = edge.GetTail()->Position();

      const auto &hop = nodes[i]->Position();
      Vector<DoubleType> vop(-hop.Getx(), -hop.Gety(), -hop.Getz());


      // This is the vector from the triangle center to the midpoint of the
      // edge and should be equivalent to doing the cross product
      Vector<DoubleType> vm(h0.Getx(), h0.Gety(), h0.Getz());
      vm += Vector<DoubleType>(h1.Getx(), h1.Gety(), h1.Getz());
      vm *= 0.5;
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

