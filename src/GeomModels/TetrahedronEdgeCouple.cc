/***
DEVSIM
Copyright 2013 DEVSIM LLC

SPDX-License-Identifier: Apache-2.0
***/

#include "TetrahedronEdgeCouple.hh"
#include "Region.hh"
#include "dsAssert.hh"
#include "Vector.hh"
#include "Tetrahedron.hh"
#include "Edge.hh"
#include "Node.hh"
#include "EdgeData.hh"
#include "Triangle.hh"
#include "OutputStream.hh"
#include "GlobalData.hh"
#include "OutputStream.hh"
#include "ObjectHolder.hh"

template <typename DoubleType>
TetrahedronEdgeCouple<DoubleType>::TetrahedronEdgeCouple(RegionPtr rp) :
TetrahedronEdgeModel("ElementEdgeCouple", rp, TetrahedronEdgeModel::DisplayType::SCALAR)
{
}

template <typename DoubleType>
void TetrahedronEdgeCouple<DoubleType>::derived_init()
{
}

template <typename DoubleType>
void TetrahedronEdgeCouple<DoubleType>::calcTetrahedronEdgeScalarValues() const
{
  const size_t dimension=GetRegion().GetDimension();

  dsAssert(dimension == 3, "UNEXPECTED");

  calcTetrahedronEdgeCouple();
}

template <typename DoubleType>
void TetrahedronEdgeCouple<DoubleType>::calcTetrahedronEdgeCouple() const
{
  const Region &region = GetRegion();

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
  const std::vector<Vector<DoubleType>> tetrahedronCenters = GetRegion().template GetTetrahedronCenters<DoubleType>();
  const std::vector<Vector<DoubleType>> triangleCenters    = GetRegion().template GetTriangleCenters<DoubleType>();
  const Region::TetrahedronToConstEdgeDataList_t &ttelist = GetRegion().GetTetrahedronToEdgeDataList();

  const ConstTetrahedronList &tetrahedronList = GetRegion().GetTetrahedronList();

  const ConstEdgeList &edgeList = GetRegion().GetEdgeList();

  const Region::TetrahedronToConstTriangleList_t &tetrahedronToTriangleList = GetRegion().GetTetrahedronToTriangleList();

  //// Make this part of region, if useful
  std::vector<Vector<DoubleType>> edgeCenters(edgeList.size());
  std::vector<Vector<DoubleType>> unitEdgeVector(edgeList.size());
  std::vector<DoubleType> edgeLength(edgeList.size());
  for (size_t i = 0; i < edgeList.size(); ++i)
  {
      const Edge &edge = *(edgeList[i]);
      const auto &h0 = edge.GetHead()->Position();
      const auto &h1 = edge.GetTail()->Position();
      Vector<DoubleType> edgeCenter = ConvertPosition<DoubleType>(h0);
      edgeCenter += ConvertPosition<DoubleType>(h1);
      edgeCenter *= 0.5;
      edgeCenters[i] = edgeCenter;
      unitEdgeVector[i] = ConvertPosition<DoubleType>(h1) - ConvertPosition<DoubleType>(h0);
      edgeLength[i] = magnitude(unitEdgeVector[i]);
      unitEdgeVector[i] /= edgeLength[i]; // Normalize the edge vector

  }

  Vector<DoubleType> faceToTetCenter[4];
  Vector<DoubleType> faceCenter[4];

  std::vector<DoubleType> ev_unsigned(6*tetrahedronList.size());
  std::vector<DoubleType> ev_signed(6*tetrahedronList.size());
  DoubleType unsignedTotalVolume{};
  DoubleType signedTotalVolume{};
  DoubleType totalVolume{};
  for (size_t ti = 0; ti < tetrahedronList.size(); ++ti)
  {
    const Vector<DoubleType> &tetrahedronCenter = tetrahedronCenters[ti];

    const ConstTriangleList &triangleList = tetrahedronToTriangleList[ti];
    /// A tet only has 4 triangles
    for (size_t i = 0; i < 4; ++i)
    {
      faceCenter[i] = triangleCenters[triangleList[i]->GetIndex()];
      Vector<DoubleType> v1 = faceCenter[i];
      v1 -= tetrahedronCenter;
      faceToTetCenter[i] = v1;
    }

    const ConstEdgeDataList &edgeDataList = ttelist[ti];
    dsAssert(edgeDataList.size() == 6, "UNEXPECTED");
    DoubleType unsignedVolume{};
    DoubleType unsignedArea{};
    DoubleType signedVolume{};
    DoubleType signedArea{};
    static const DoubleType one_third = static_cast<DoubleType>(1.0) / static_cast<DoubleType>(3.0);
    static const DoubleType one_half = static_cast<DoubleType>(0.5);
    for (size_t ei = 0; ei < 6; ++ei)
    {
      const EdgeData &edgedata = *(edgeDataList[ei]);

      Vector<DoubleType> v0 = tetrahedronCenter;
      v0 -= edgeCenters[edgedata.edge->GetIndex()];

      /// The edgeCouple is from center of Tetrahedron to each triangle side to the tetrahedron edge index
      const Vector<DoubleType> &v1 = faceToTetCenter[edgedata.triangle_index[0]];
      const Vector<DoubleType> &v2 = faceToTetCenter[edgedata.triangle_index[1]];
      unsignedArea = 0.5 * (magnitude(cross_prod(v0, v1)) + magnitude(cross_prod(v0, v2)));
      unsignedVolume += unsignedArea * edgeLength[edgedata.edge->GetIndex()];
      ev_unsigned[6*ti + ei] = unsignedArea;

      const auto &f1 = faceCenter[edgedata.triangle_index[0]];
      const auto &f2 = faceCenter[edgedata.triangle_index[1]];
      const auto &m_e = edgeCenters[edgedata.edge->GetIndex()];
      auto A_vec = one_half * cross_prod(f1 - f2, tetrahedronCenter - m_e);
      signedArea = dot_prod(A_vec, unitEdgeVector[edgedata.edge->GetIndex()]);
      signedVolume += signedArea * edgeLength[edgedata.edge->GetIndex()];
      ev_signed[6*ti + ei] = signedArea;
    }
    unsignedVolume *= one_third; // Each edge contributes 1/3 of its volume to the tetrahedron
    signedVolume *= one_third; // Each edge contributes 1/3 of its volume to the tetrahedron
    totalVolume += GetVolume<DoubleType>(*tetrahedronList[ti]);
    unsignedTotalVolume += unsignedVolume;
    signedTotalVolume += signedVolume;
  }
  /** Signed Volume
 def dual_face_area(va, vb, m_e, f1, f2, c):
    # Area vector of the two triangles combined
    A_vec = 0.5 * np.cross(f1 - f2, c - m_e)

    # Signed scalar area (projected along edge direction)
    e_hat = (vb - va) / np.linalg.norm(vb - va)
    signed_area = np.dot(A_vec, e_hat)

    # Unsigned total area of the two triangles
    a1 = 0.5 * np.linalg.norm(np.cross(f1 - m_e, c - m_e))
    a2 = 0.5 * np.linalg.norm(np.cross(c - m_e, f2 - m_e))
    unsigned_area = a1 + a2

    return A_vec, signed_area, unsigned_area
  */

  {
    const Region &region = GetRegion();
    std::ostringstream os;
    os << "Device \"" << region.GetDeviceName() << "\" Region \"" << region.GetName()
      << " signed total volume: " << signedTotalVolume
      << " unsigned total volume: " << unsignedTotalVolume
      << " total volume: " << totalVolume
      << " signed_element_edge_couple: " << (signed_element_edge_couple ? "True" : "False")
      << "\n";

    OutputStream::WriteOut(OutputStream::OutputType::INFO, os.str());
  }

  if (signed_element_edge_couple)
  {
    SetValues(ev_signed);
  }
  else
  {
    SetValues(ev_unsigned);
  }
}
template <typename DoubleType>
void TetrahedronEdgeCouple<DoubleType>::Serialize(std::ostream &of) const
{
  SerializeBuiltIn(of);
}

template class TetrahedronEdgeCouple<double>;
#ifdef DEVSIM_EXTENDED_PRECISION
#include "Float128.hh"
template class TetrahedronEdgeCouple<float128>;
#endif

