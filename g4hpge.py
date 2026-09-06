"""
g4hpge.py - generates a Geant4 project that measures HPGe detector response.

The project it writes is a small, single-purpose executable:

    HPGeResponse <energy_keV> <n_events> <out.csv> [seed]

It fires monoenergetic gammas, records the energy deposited in the ACTIVE
germanium for every event, and writes a pulse-height histogram. Running it
across an energy grid gives the response matrix that replaces the parametric
detector model in g4spectrum.

Design notes that matter:

* Energy deposit, not pulse height. Geant4 tells you how much energy landed in
  the crystal. It does not know about Fano statistics or preamplifier noise, so
  its full-energy peak is one bin wide. Resolution broadening is applied later,
  in g4spectrum, where it can be fitted to a real detector. Storing unbroadened
  histograms keeps that a free parameter instead of baking in a guess.

* Dead layer is geometry, not a fudge. The lithium-diffused outer contact is
  modelled as real germanium that simply is not scored. It dominates efficiency
  below about 100 keV, so getting it wrong invalidates the low-energy end.

* Serial, one energy per process. The sweep is embarrassingly parallel across
  energies, so the driver runs several processes at once. That avoids merging
  histograms across Geant4 worker threads entirely.

* No macros. Energy, event count and output path come in as argv, so the driver
  never has to write a macro file per point.
"""

import hashlib
import math
import os
import re
import textwrap

# Source geometry options.
SOURCE_POINT = "point"        # point source on the detector axis
SOURCE_VOLUME = "volume"      # uniformly distributed through the sample

# Bumped when the DEFAULT geometry changes meaningfully. A saved config from an
# earlier version silently overrides new defaults, so it has to be detected
# rather than merged.
CONFIG_VERSION = 2


def default_detector():
    """
    A realistic INAA counting setup.

    Dimensions follow published NAA practice rather than round numbers:

    * Crystal 50.8 mm diameter by 54 mm long. That is the geometry of a real
      coaxial detector used for INAA of geological reference materials.
    * Sample 100 mg. Typical NAA sample masses are 100-250 mg; above that,
      self-shielding and self-attenuation start to bite.
    * Heat-sealed polyethylene vial. Standard NAA practice, and it is not
      cosmetic: the wall attenuates low-energy gammas before they ever reach
      the detector.
    * Counted 25 mm from the end cap. Closer gives more counts but more true
      coincidence summing; labs trade these off per measurement.

    Replace the crystal and dead layer values with your detector's data sheet
    when you have it. The dead layer especially dominates efficiency below
    about 100 keV.
    """
    return {
        "config_version": CONFIG_VERSION,
        # --- crystal ---
        "crystal_radius": 25.4,
        "crystal_length": 54.0,
        "bore_radius": 5.0,
        "bore_depth": 38.0,
        "dead_layer_outer": 0.7,     # Li-diffused n+ contact, side
        "dead_layer_front": 0.7,     # same, front face
        # --- cryostat ---
        "endcap_thickness": 1.0,     # aluminium window
        "endcap_gap": 5.0,           # vacuum between window and crystal face
        "endcap_material": "G4_Al",
        "housing_radius": 32.0,
        # --- sample and vial ---
        "sample_mass_mg": 100.0,
        "sample_radius": 5.0,        # inner radius of a standard small PE vial
        "sample_packing_density": 1.5,   # g/cm3, loose powder in a vial
        "sample_height": 0.0,        # 0 = derive from mass and packing density
        "sample_material": "G4_SILICON_DIOXIDE",
        "vial_wall": 1.0,            # polyethylene wall and base
        "vial_material": "G4_POLYETHYLENE",
        "sample_distance": 25.0,     # vial base to end cap outer face
        # --- source ---
        "source_mode": SOURCE_VOLUME,
        # --- histogram ---
        "bin_kev": 1.0,
        "emax_kev": 3000.0,
        # --- physics ---
        # "opt4" G4EmStandardPhysics_option4, "livermore", or "penelope".
        # Hadronic physics is deliberately absent: gammas into germanium.
        "em_physics": "opt4",
        "range_cut_mm": 0.05,
    }


def sample_density_g_cm3(det):
    """Packing density of the sample powder, g/cm3."""
    return float(det.get("sample_packing_density", 1.5) or 1.5)


def sample_height_mm(det):
    """
    Height the sample actually occupies in the vial.

    Derived from mass and packing density rather than set independently. Weigh
    out 100 mg of rock powder into a 10 mm vial and it forms a thin disc under
    a millimetre thick - not the centimetre-deep cylinder you get if you invent
    a height and back out a density. That difference matters, because sample
    thickness controls self-attenuation of the low-energy lines.
    """
    explicit = float(det.get("sample_height", 0) or 0)
    if explicit > 0:
        return explicit
    mass_g = float(det.get("sample_mass_mg", 100.0)) / 1000.0
    rho = sample_density_g_cm3(det)
    r_cm = float(det["sample_radius"]) / 10.0
    if rho <= 0 or r_cm <= 0:
        return 1.0
    volume_cm3 = mass_g / rho
    h_cm = volume_cm3 / (math.pi * r_cm * r_cm)
    return max(h_cm * 10.0, 0.05)


def resolved(det):
    """Config with derived values filled in, for the generator and the UI."""
    out = dict(det)
    out["sample_height"] = sample_height_mm(det)
    out["sample_density"] = sample_density_g_cm3(det)
    return out


def geometry_fingerprint(det):
    """
    Short hash of every value that is baked into the C++ at generate time.

    Written into each output file so a stale executable is caught immediately.
    Editing the config and forgetting to rebuild produces results that look
    perfectly reasonable and are silently answering the wrong question.
    """
    r = resolved(det)
    keys = ("crystal_radius", "crystal_length", "bore_radius", "bore_depth",
            "dead_layer_outer", "dead_layer_front", "endcap_thickness",
            "endcap_gap", "endcap_material", "housing_radius",
            "sample_radius", "sample_height", "sample_density",
            "sample_material", "vial_wall", "vial_material",
            "sample_distance", "source_mode", "bin_kev", "emax_kev",
            "em_physics", "range_cut_mm")
    blob = "|".join(f"{k}={r.get(k)}" for k in keys)
    return hashlib.sha1(blob.encode("ascii", "replace")).hexdigest()[:12]


def _validate(det):
    errors = []
    if det["crystal_radius"] <= 0 or det["crystal_length"] <= 0:
        errors.append("Crystal radius and length must be positive.")
    if det["bore_radius"] < 0 or det["bore_depth"] < 0:
        errors.append("Bore radius and depth cannot be negative.")
    if det["bore_radius"] >= det["crystal_radius"]:
        errors.append("Bore radius must be smaller than the crystal radius.")
    if det["bore_depth"] >= det["crystal_length"]:
        errors.append("Bore depth must be less than the crystal length.")
    if det["dead_layer_outer"] < 0 or det["dead_layer_front"] < 0:
        errors.append("Dead layer thicknesses cannot be negative.")
    if det["dead_layer_outer"] + det["bore_radius"] >= det["crystal_radius"]:
        errors.append("Dead layer leaves no active germanium radially.")
    if det["dead_layer_front"] >= det["crystal_length"]:
        errors.append("Front dead layer is thicker than the crystal.")
    if det["endcap_thickness"] <= 0:
        errors.append("End cap thickness must be positive.")
    if det["sample_radius"] <= 0:
        errors.append("Sample radius must be positive.")
    if sample_height_mm(det) <= 0:
        errors.append("Sample height works out as zero. Check mass and density.")
    if det.get("vial_wall", 0) < 0:
        errors.append("Vial wall thickness cannot be negative.")
    if float(det.get("sample_mass_mg", 0) or 0) < 0:
        errors.append("Sample mass cannot be negative.")
    rho = sample_density_g_cm3(det)
    if rho > 25.0 or rho < 0.01:
        errors.append(f"Packing density {rho:g} g/cm3 is not physical.")
    if det["bin_kev"] <= 0 or det["emax_kev"] <= 0:
        errors.append("Histogram binning must be positive.")
    if det["emax_kev"] / det["bin_kev"] > 200000:
        errors.append("That binning gives an unreasonable number of bins.")
    if det["source_mode"] not in (SOURCE_POINT, SOURCE_VOLUME):
        errors.append("Source mode must be 'point' or 'volume'.")
    if det.get("em_physics", "opt4") not in ("opt4", "livermore", "penelope"):
        errors.append("em_physics must be 'opt4', 'livermore' or 'penelope'.")
    return errors


# ---------------------------------------------------------------------------
# C++ sources
# ---------------------------------------------------------------------------

def _detector_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_DETECTOR_HH
        #define HPGE_DETECTOR_HH

        #include "G4VUserDetectorConstruction.hh"
        #include "globals.hh"

        class G4VPhysicalVolume;
        class G4LogicalVolume;

        /// Coaxial HPGe detector with an explicit dead layer, end cap and sample.
        /// Generated by the Geant4 Project Builder.
        class HPGeDetector : public G4VUserDetectorConstruction
        {
          public:
            HPGeDetector() = default;
            ~HPGeDetector() override = default;

            G4VPhysicalVolume* Construct() override;

            /// The volume whose energy deposit becomes the pulse height.
            static G4LogicalVolume* GetActiveVolume() { return fActive; }
            /// Where primaries are generated when using a volume source.
            static G4double SampleRadius();
            static G4double SampleHeight();
            static G4double SampleCentreZ();

          private:
            static G4LogicalVolume* fActive;
        };

        #endif
        """)


def _detector_cc(det):
    d = resolved(det)
    # Active germanium: inside the dead layer, outside the bore.
    active_rmax = d["crystal_radius"] - d["dead_layer_outer"]
    active_len = d["crystal_length"] - d["dead_layer_front"]

    return textwrap.dedent(f"""\
        #include "HPGeDetector.hh"
        #include "G4NistManager.hh"
        #include "G4Material.hh"
        #include "G4Box.hh"
        #include "G4Tubs.hh"
        #include "G4LogicalVolume.hh"
        #include "G4PVPlacement.hh"
        #include "G4SystemOfUnits.hh"
        #include "G4VisAttributes.hh"
        #include "G4Colour.hh"

        G4LogicalVolume* HPGeDetector::fActive = nullptr;

        // Geometry constants, in millimetres, baked in by the generator.
        namespace {{
          const G4double kCrystalR      = {d['crystal_radius']}*mm;
          const G4double kCrystalL      = {d['crystal_length']}*mm;
          const G4double kBoreR         = {d['bore_radius']}*mm;
          const G4double kBoreDepth     = {d['bore_depth']}*mm;
          const G4double kDeadOuter     = {d['dead_layer_outer']}*mm;
          const G4double kDeadFront     = {d['dead_layer_front']}*mm;
          const G4double kEndcapT       = {d['endcap_thickness']}*mm;
          const G4double kEndcapGap     = {d['endcap_gap']}*mm;
          const G4double kHousingR      = {d['housing_radius']}*mm;
          const G4double kSampleR       = {d['sample_radius']}*mm;
          const G4double kSampleH       = {d['sample_height']}*mm;
          const G4double kSampleDist    = {d['sample_distance']}*mm;
          const G4double kVialWall      = {d.get('vial_wall', 1.0)}*mm;
          const G4double kActiveRMax    = {active_rmax}*mm;
          const G4double kActiveL       = {active_len}*mm;
        }}

        G4double HPGeDetector::SampleRadius()  {{ return kSampleR; }}
        G4double HPGeDetector::SampleHeight()  {{ return kSampleH; }}

        // Crystal front face sits at z = 0. Everything above it is end cap,
        // gap and sample; the crystal extends to negative z.
        G4double HPGeDetector::SampleCentreZ()
        {{
          // sample_distance is measured from the end cap face to the vial BASE,
          // so the powder itself starts one wall thickness higher.
          return kEndcapGap + kEndcapT + kSampleDist + kVialWall + 0.5*kSampleH;
        }}

        G4VPhysicalVolume* HPGeDetector::Construct()
        {{
          G4NistManager* nist = G4NistManager::Instance();
          G4Material* vacuum = nist->FindOrBuildMaterial("G4_Galactic");
          G4Material* air    = nist->FindOrBuildMaterial("G4_AIR");
          G4Material* ge     = nist->FindOrBuildMaterial("G4_Ge");
          G4Material* endcap = nist->FindOrBuildMaterial("{d['endcap_material']}");
          G4Material* vialMat = nist->FindOrBuildMaterial("{d.get('vial_material', 'G4_POLYETHYLENE')}");

          // Sample built at its PACKING density, not the solid density of the
          // mineral. Loose powder in a vial is roughly half solid density, and
          // that changes how much it attenuates its own low-energy gammas.
          G4Material* nistSample = nist->FindOrBuildMaterial("{d['sample_material']}");
          G4Material* sampleMat = new G4Material(
              "SamplePacked", {d['sample_density']}*g/cm3, nistSample,
              nistSample->GetState(), nistSample->GetTemperature(),
              nistSample->GetPressure());

          // --- World ---
          const G4double worldR = kHousingR + kSampleR + kVialWall + 100.*mm;
          const G4double worldHalfZ = kCrystalL + kEndcapGap + kEndcapT
                                    + kSampleDist + kSampleH + 2.*kVialWall + 100.*mm;
          auto* solidWorld = new G4Tubs("World", 0., worldR, worldHalfZ, 0., 360.*deg);
          auto* logicWorld = new G4LogicalVolume(solidWorld, air, "World");
          auto* physWorld = new G4PVPlacement(nullptr, G4ThreeVector(), logicWorld,
                                              "World", nullptr, false, 0, true);

          // --- Aluminium end cap: side wall plus the entrance window ---
          auto* solidWindow = new G4Tubs("Window", 0., kHousingR, 0.5*kEndcapT,
                                         0., 360.*deg);
          auto* logicWindow = new G4LogicalVolume(solidWindow, endcap, "Window");
          new G4PVPlacement(nullptr,
                            G4ThreeVector(0, 0, kEndcapGap + 0.5*kEndcapT),
                            logicWindow, "Window", logicWorld, false, 0, true);

          auto* solidWall = new G4Tubs("Wall", kHousingR - kEndcapT, kHousingR,
                                       0.5*(kCrystalL + kEndcapGap), 0., 360.*deg);
          auto* logicWall = new G4LogicalVolume(solidWall, endcap, "Wall");
          new G4PVPlacement(nullptr,
                            G4ThreeVector(0, 0, 0.5*kEndcapGap - 0.5*kCrystalL),
                            logicWall, "Wall", logicWorld, false, 0, true);

          // --- Vacuum inside the end cap ---
          auto* solidVac = new G4Tubs("Vacuum", 0., kHousingR - kEndcapT,
                                      0.5*(kCrystalL + kEndcapGap), 0., 360.*deg);
          auto* logicVac = new G4LogicalVolume(solidVac, vacuum, "Vacuum");
          new G4PVPlacement(nullptr,
                            G4ThreeVector(0, 0, 0.5*kEndcapGap - 0.5*kCrystalL),
                            logicVac, "Vacuum", logicWorld, false, 0, true);

          // --- Germanium crystal, full envelope (dead layer is the shell that
          //     is left over once the active volume is placed inside it) ---
          auto* solidCrystal = new G4Tubs("Crystal", 0., kCrystalR,
                                          0.5*kCrystalL, 0., 360.*deg);
          auto* logicCrystal = new G4LogicalVolume(solidCrystal, ge, "Crystal");
          // Crystal front face at z = 0, so its centre sits half a length below.
          new G4PVPlacement(nullptr,
                            G4ThreeVector(0, 0, -0.5*kEndcapGap),
                            logicCrystal, "Crystal", logicVac, false, 0, true);

          // --- Active germanium: scored. Sits behind the front dead layer and
          //     inside the outer dead layer. ---
          auto* solidActive = new G4Tubs("Active", 0., kActiveRMax,
                                         0.5*kActiveL, 0., 360.*deg);
          auto* logicActive = new G4LogicalVolume(solidActive, ge, "Active");
          new G4PVPlacement(nullptr,
                            G4ThreeVector(0, 0, -0.5*kDeadFront),
                            logicActive, "Active", logicCrystal, false, 0, true);
          fActive = logicActive;

          // --- Central bore, open from the back face ---
          if (kBoreR > 0. && kBoreDepth > 0.) {{
            auto* solidBore = new G4Tubs("Bore", 0., kBoreR, 0.5*kBoreDepth,
                                         0., 360.*deg);
            auto* logicBore = new G4LogicalVolume(solidBore, vacuum, "Bore");
            // Active volume is centred at -kDeadFront/2 in crystal coordinates;
            // inside it, the back face is at -kActiveL/2.
            new G4PVPlacement(nullptr,
                              G4ThreeVector(0, 0, -0.5*kActiveL + 0.5*kBoreDepth),
                              logicBore, "Bore", logicActive, false, 0, true);
          }}

          // --- Polyethylene vial ---
          // Not cosmetic. NAA samples are counted inside heat-sealed PE vials,
          // and the wall attenuates low-energy gammas before they ever reach
          // the crystal. Leaving it out inflates efficiency below ~100 keV.
          if (kVialWall > 0.) {{
            const G4double vialOuterR = kSampleR + kVialWall;
            const G4double vialTotalH = kSampleH + 2.*kVialWall;
            const G4double vialCentre = SampleCentreZ();

            auto* solidVialOut = new G4Tubs("VialOuter", 0., vialOuterR,
                                            0.5*vialTotalH, 0., 360.*deg);
            auto* logicVial = new G4LogicalVolume(solidVialOut, vialMat, "Vial");
            new G4PVPlacement(nullptr, G4ThreeVector(0, 0, vialCentre),
                              logicVial, "Vial", logicWorld, false, 0, true);

            // Sample sits in the cavity, so it is a daughter of the vial.
            auto* solidSample = new G4Tubs("Sample", 0., kSampleR,
                                           0.5*kSampleH, 0., 360.*deg);
            auto* logicSample = new G4LogicalVolume(solidSample, sampleMat, "Sample");
            new G4PVPlacement(nullptr, G4ThreeVector(0, 0, 0),
                              logicSample, "Sample", logicVial, false, 0, true);
            logicSample->SetVisAttributes(new G4VisAttributes(G4Colour(1.0, 0.7, 0.2)));
            logicVial->SetVisAttributes(new G4VisAttributes(G4Colour(0.8, 0.8, 0.9, 0.3)));
          }} else {{
            auto* solidSample = new G4Tubs("Sample", 0., kSampleR, 0.5*kSampleH,
                                           0., 360.*deg);
            auto* logicSample = new G4LogicalVolume(solidSample, sampleMat, "Sample");
            new G4PVPlacement(nullptr, G4ThreeVector(0, 0, SampleCentreZ()),
                              logicSample, "Sample", logicWorld, false, 0, true);
            logicSample->SetVisAttributes(new G4VisAttributes(G4Colour(1.0, 0.7, 0.2)));
          }}

          logicWorld->SetVisAttributes(G4VisAttributes::GetInvisible());
          logicActive->SetVisAttributes(new G4VisAttributes(G4Colour(0.3, 0.8, 1.0)));
          logicCrystal->SetVisAttributes(new G4VisAttributes(G4Colour(0.2, 0.4, 0.5)));

          return physWorld;
        }}
        """)


def _primary_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_PRIMARY_HH
        #define HPGE_PRIMARY_HH

        #include "G4VUserPrimaryGeneratorAction.hh"
        #include "globals.hh"

        class G4ParticleGun;
        class G4Event;

        class HPGePrimary : public G4VUserPrimaryGeneratorAction
        {
          public:
            explicit HPGePrimary(G4double energy_keV);
            ~HPGePrimary() override;

            void GeneratePrimaries(G4Event* event) override;

          private:
            G4ParticleGun* fGun = nullptr;
        };

        #endif
        """)


def _primary_cc(det):
    if det["source_mode"] == SOURCE_POINT:
        position_block = textwrap.dedent("""\
              // Point source on the axis, at the sample centre height.
              const G4double z = HPGeDetector::SampleCentreZ();
              fGun->SetParticlePosition(G4ThreeVector(0., 0., z));
            """)
    else:
        position_block = textwrap.dedent("""\
              // Uniformly through the sample volume. Rejection-free: sampling
              // r as sqrt(uniform) gives a flat areal density, which is what a
              // real sample has. This is what folds in self-attenuation.
              const G4double rmax = HPGeDetector::SampleRadius();
              const G4double h    = HPGeDetector::SampleHeight();
              const G4double zc   = HPGeDetector::SampleCentreZ();

              const G4double r    = rmax * std::sqrt(G4UniformRand());
              const G4double phi  = 2.*CLHEP::pi * G4UniformRand();
              const G4double z    = zc + h * (G4UniformRand() - 0.5);
              fGun->SetParticlePosition(
                  G4ThreeVector(r*std::cos(phi), r*std::sin(phi), z));
            """)

    return textwrap.dedent(f"""\
        #include "HPGePrimary.hh"
        #include "HPGeDetector.hh"
        #include "G4ParticleGun.hh"
        #include "G4ParticleTable.hh"
        #include "G4SystemOfUnits.hh"
        #include "G4PhysicalConstants.hh"
        #include "Randomize.hh"
        #include "G4Event.hh"
        #include <cmath>

        HPGePrimary::HPGePrimary(G4double energy_keV)
        {{
          fGun = new G4ParticleGun(1);
          fGun->SetParticleDefinition(
              G4ParticleTable::GetParticleTable()->FindParticle("gamma"));
          fGun->SetParticleEnergy(energy_keV*keV);
        }}

        HPGePrimary::~HPGePrimary()
        {{
          delete fGun;
        }}

        void HPGePrimary::GeneratePrimaries(G4Event* event)
        {{
        __POSITION__
          // Isotropic 4 pi. The response is normalised per emitted gamma, so the
          // solid angle subtended by the detector is part of what we measure and
          // must not be biased away.
          const G4double cosTheta = 2.*G4UniformRand() - 1.;
          const G4double sinTheta = std::sqrt(1. - cosTheta*cosTheta);
          const G4double phiDir   = 2.*CLHEP::pi * G4UniformRand();
          fGun->SetParticleMomentumDirection(
              G4ThreeVector(sinTheta*std::cos(phiDir),
                            sinTheta*std::sin(phiDir),
                            cosTheta));

          fGun->GeneratePrimaryVertex(event);
        }}
        """).replace("__POSITION__\n", textwrap.indent(position_block, "  "))


def _run_action_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_RUN_ACTION_HH
        #define HPGE_RUN_ACTION_HH

        #include "G4UserRunAction.hh"
        #include "globals.hh"
        #include <vector>
        #include <string>

        class G4Run;

        /// Accumulates the pulse-height histogram and writes it as CSV.
        ///
        /// The histogram is hand-rolled rather than using G4AnalysisManager: the
        /// output is a single one-dimensional array, and doing it directly avoids
        /// both the analysis manager's file-naming conventions and its API
        /// differences between Geant4 versions.
        class HPGeRunAction : public G4UserRunAction
        {
          public:
            HPGeRunAction(G4double energy_keV, const std::string& outfile,
                          G4double binWidth_keV, G4double emax_keV,
                          const std::string& geometryTag);
            ~HPGeRunAction() override = default;

            void BeginOfRunAction(const G4Run*) override;
            void EndOfRunAction(const G4Run*) override;

            void FillDeposit(G4double edep_keV);

          private:
            G4double fEnergy;
            std::string fOut;
            G4double fBin;
            G4double fEmax;
            std::string fTag;
            std::vector<long> fCounts;
            long fOverflow = 0;
            long fEmpty = 0;
        };

        #endif
        """)


def _run_action_cc():
    return textwrap.dedent("""\
        #include "HPGeRunAction.hh"
        #include "G4Run.hh"
        #include "G4SystemOfUnits.hh"
        #include <fstream>
        #include <iostream>
        #include <iomanip>

        HPGeRunAction::HPGeRunAction(G4double energy_keV, const std::string& outfile,
                                     G4double binWidth_keV, G4double emax_keV,
                                     const std::string& geometryTag)
          : fEnergy(energy_keV), fOut(outfile), fBin(binWidth_keV),
            fEmax(emax_keV), fTag(geometryTag)
        {
          const size_t nbins = static_cast<size_t>(emax_keV / binWidth_keV + 0.5);
          fCounts.assign(nbins, 0);
        }

        void HPGeRunAction::BeginOfRunAction(const G4Run*)
        {
          std::fill(fCounts.begin(), fCounts.end(), 0);
          fOverflow = 0;
          fEmpty = 0;
        }

        void HPGeRunAction::FillDeposit(G4double edep_keV)
        {
          if (edep_keV <= 0.) { ++fEmpty; return; }
          const size_t bin = static_cast<size_t>(edep_keV / fBin);
          if (bin >= fCounts.size()) { ++fOverflow; return; }
          ++fCounts[bin];
        }

        void HPGeRunAction::EndOfRunAction(const G4Run* run)
        {
          const G4int nEvents = run->GetNumberOfEvent();
          std::ofstream f(fOut.c_str());
          if (!f) {
            std::cerr << "ERROR: cannot write " << fOut << std::endl;
            return;
          }
          // Header carries everything the driver needs to normalise the column.
          f << "# source_energy_keV," << std::setprecision(10) << fEnergy << "\\n";
          f << "# events," << nEvents << "\\n";
          f << "# bin_width_keV," << fBin << "\\n";
          f << "# emax_keV," << fEmax << "\\n";
          f << "# empty_events," << fEmpty << "\\n";
          f << "# overflow_events," << fOverflow << "\\n";
          f << "# geometry_tag," << fTag << "\\n";
          f << "bin,edep_keV,counts\\n";
          for (size_t i = 0; i < fCounts.size(); ++i) {
            if (fCounts[i] == 0) continue;          // sparse: skip empty bins
            f << i << "," << (i + 0.5) * fBin << "," << fCounts[i] << "\\n";
          }
          f.close();

          long total = 0;
          for (size_t i = 0; i < fCounts.size(); ++i) total += fCounts[i];
          std::cout << "Energy " << fEnergy << " keV: " << nEvents << " events, "
                    << total << " with deposit, wrote " << fOut << std::endl;
        }
        """)


def _event_action_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_EVENT_ACTION_HH
        #define HPGE_EVENT_ACTION_HH

        #include "G4UserEventAction.hh"
        #include "globals.hh"

        class HPGeRunAction;

        class HPGeEventAction : public G4UserEventAction
        {
          public:
            explicit HPGeEventAction(HPGeRunAction* runAction);
            ~HPGeEventAction() override = default;

            void BeginOfEventAction(const G4Event*) override;
            void EndOfEventAction(const G4Event*) override;

            void Add(G4double edep) { fEdep += edep; }

          private:
            HPGeRunAction* fRun = nullptr;
            G4double fEdep = 0.;
        };

        #endif
        """)


def _event_action_cc():
    return textwrap.dedent("""\
        #include "HPGeEventAction.hh"
        #include "HPGeRunAction.hh"
        #include "G4SystemOfUnits.hh"

        HPGeEventAction::HPGeEventAction(HPGeRunAction* runAction) : fRun(runAction) {}

        void HPGeEventAction::BeginOfEventAction(const G4Event*)
        {
          fEdep = 0.;
        }

        void HPGeEventAction::EndOfEventAction(const G4Event*)
        {
          // One event is one pulse: the total energy left in the active volume by
          // the primary and every secondary it produced.
          fRun->FillDeposit(fEdep / keV);
        }
        """)


def _stepping_cc():
    return textwrap.dedent("""\
        #include "HPGeStepping.hh"
        #include "HPGeEventAction.hh"
        #include "HPGeDetector.hh"
        #include "G4Step.hh"
        #include "G4LogicalVolume.hh"

        HPGeStepping::HPGeStepping(HPGeEventAction* ea) : fEvent(ea) {}

        void HPGeStepping::UserSteppingAction(const G4Step* step)
        {
          // Only the active germanium counts. Energy deposited in the dead layer,
          // the bore, the end cap or the sample is real but produces no signal.
          if (step->GetPreStepPoint()->GetTouchableHandle()->GetVolume()
                  ->GetLogicalVolume() != HPGeDetector::GetActiveVolume()) {
            return;
          }
          const G4double edep = step->GetTotalEnergyDeposit();
          if (edep > 0.) fEvent->Add(edep);
        }
        """)


def _stepping_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_STEPPING_HH
        #define HPGE_STEPPING_HH

        #include "G4UserSteppingAction.hh"
        #include "globals.hh"

        class HPGeEventAction;

        class HPGeStepping : public G4UserSteppingAction
        {
          public:
            explicit HPGeStepping(HPGeEventAction* ea);
            ~HPGeStepping() override = default;

            void UserSteppingAction(const G4Step* step) override;

          private:
            HPGeEventAction* fEvent = nullptr;
        };

        #endif
        """)


def _action_init_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_ACTION_INIT_HH
        #define HPGE_ACTION_INIT_HH

        #include "G4VUserActionInitialization.hh"
        #include "globals.hh"
        #include <string>

        class HPGeActionInit : public G4VUserActionInitialization
        {
          public:
            HPGeActionInit(G4double energy_keV, const std::string& outfile,
                           G4double bin_keV, G4double emax_keV,
                           const std::string& geometryTag);
            ~HPGeActionInit() override = default;

            void Build() const override;

          private:
            G4double fEnergy;
            std::string fOut;
            G4double fBin;
            G4double fEmax;
            std::string fTag;
        };

        #endif
        """)


def _action_init_cc():
    return textwrap.dedent("""\
        #include "HPGeActionInit.hh"
        #include "HPGePrimary.hh"
        #include "HPGeRunAction.hh"
        #include "HPGeEventAction.hh"
        #include "HPGeStepping.hh"

        HPGeActionInit::HPGeActionInit(G4double energy_keV, const std::string& outfile,
                                       G4double bin_keV, G4double emax_keV,
                                       const std::string& geometryTag)
          : fEnergy(energy_keV), fOut(outfile), fBin(bin_keV), fEmax(emax_keV),
            fTag(geometryTag) {}

        void HPGeActionInit::Build() const
        {
          SetUserAction(new HPGePrimary(fEnergy));

          auto* runAction = new HPGeRunAction(fEnergy, fOut, fBin, fEmax, fTag);
          SetUserAction(runAction);

          auto* eventAction = new HPGeEventAction(runAction);
          SetUserAction(eventAction);

          SetUserAction(new HPGeStepping(eventAction));
        }
        """)



def _physics_hh():
    return textwrap.dedent("""\
        #ifndef HPGE_PHYSICS_HH
        #define HPGE_PHYSICS_HH

        #include "G4VModularPhysicsList.hh"
        #include "globals.hh"

        /// Electromagnetic-only physics for gamma transport in germanium.
        ///
        /// Built directly rather than via G4PhysListFactory. The factory only
        /// knows reference lists such as FTFP_BERT, all of which register
        /// hadronic physics that is pure overhead here. Constructing the EM
        /// constructor we want is both faster and unambiguous.
        ///
        /// Atomic de-excitation is switched on explicitly: fluorescence is what
        /// produces the germanium K X-ray escape peaks about 9.9 keV below each
        /// photopeak, and those are a real feature of HPGe spectra.
        class HPGePhysics : public G4VModularPhysicsList
        {
          public:
            explicit HPGePhysics(const G4String& emOption, G4double defaultCut);
            ~HPGePhysics() override = default;
        };

        #endif
        """)


def _physics_cc():
    return textwrap.dedent("""\
        #include "HPGePhysics.hh"
        #include "G4EmStandardPhysics_option4.hh"
        #include "G4EmLivermorePhysics.hh"
        #include "G4EmPenelopePhysics.hh"
        #include "G4DecayPhysics.hh"
        #include "G4EmParameters.hh"
        #include "G4SystemOfUnits.hh"
        #include <iostream>

        HPGePhysics::HPGePhysics(const G4String& emOption, G4double defaultCut)
        {
          SetVerboseLevel(0);

          if (emOption == "livermore") {
            RegisterPhysics(new G4EmLivermorePhysics());
          } else if (emOption == "penelope") {
            RegisterPhysics(new G4EmPenelopePhysics());
          } else {
            RegisterPhysics(new G4EmStandardPhysics_option4());
          }
          RegisterPhysics(new G4DecayPhysics());

          G4EmParameters* em = G4EmParameters::Instance();
          em->SetFluo(true);      // germanium K X-ray escape peaks
          em->SetAuger(true);
          em->SetPixe(false);     // not needed for photon transport
          // Track secondaries down to low energy: the dead layer boundary is
          // only fractions of a millimetre, so a coarse cut smears it.
          em->SetLowestElectronEnergy(100.*eV);

          SetDefaultCutValue(defaultCut);
        }
        """)


def _main_cc(det):
    return textwrap.dedent(f"""\
        // HPGeResponse.cc - measures HPGe detector response at one energy.
        //
        //   HPGeResponse <energy_keV> <n_events> <out.csv> [seed]
        //
        // Writes a pulse-height histogram of energy deposited in the active
        // germanium. Divide the counts by n_events to get probability per
        // emitted gamma, which is one column of the response matrix.
        //
        // Runs single-threaded on purpose: the sweep is parallel across energies,
        // so the driver starts several of these at once. That is simpler and
        // faster than merging histograms across Geant4 worker threads.

        #include "G4RunManagerFactory.hh"
        #include "G4UImanager.hh"
        #include "G4SystemOfUnits.hh"
        #include "Randomize.hh"
        #include "HPGeDetector.hh"
        #include "HPGePhysics.hh"
        #include "HPGeActionInit.hh"
        #include <iostream>
        #include <cstdlib>
        #include <string>

        int main(int argc, char** argv)
        {{
          if (argc < 4) {{
            std::cerr << "usage: HPGeResponse <energy_keV> <n_events> <out.csv> [seed]\\n";
            return 2;
          }}
          const double energy_keV = std::atof(argv[1]);
          const long   nEvents    = std::atol(argv[2]);
          const std::string out   = argv[3];
          const long   seed       = (argc > 4) ? std::atol(argv[4]) : 12345L;

          if (energy_keV <= 0. || nEvents <= 0) {{
            std::cerr << "ERROR: energy and event count must be positive.\\n";
            return 2;
          }}

          CLHEP::HepRandom::setTheSeed(seed);

          auto* runManager =
              G4RunManagerFactory::CreateRunManager(G4RunManagerType::Serial);

          runManager->SetUserInitialization(new HPGeDetector());

          // Built directly, not looked up in G4PhysListFactory: the factory only
          // knows reference lists (FTFP_BERT and friends), and an EM constructor
          // name such as emstandard_opt4 is not one of them.
          runManager->SetUserInitialization(
              new HPGePhysics("{det['em_physics']}", {det['range_cut_mm']}*mm));

          runManager->SetUserInitialization(
              new HPGeActionInit(energy_keV, out, {det['bin_kev']}, {det['emax_kev']},
                                 "{geometry_fingerprint(det)}"));

          G4UImanager* ui = G4UImanager::GetUIpointer();
          ui->ApplyCommand("/run/verbose 0");
          ui->ApplyCommand("/event/verbose 0");
          ui->ApplyCommand("/tracking/verbose 0");
          ui->ApplyCommand("/run/initialize");

          runManager->BeamOn(nEvents);

          delete runManager;
          return 0;
        }}
        """)


def _cmakelists():
    return textwrap.dedent("""\
        cmake_minimum_required(VERSION 3.16...3.27)
        project(HPGeResponse)

        # No vis or ui components: this executable never opens a window, and
        # asking for them only makes it harder to build on headless machines.
        find_package(Geant4 REQUIRED)
        include(${Geant4_USE_FILE})

        file(GLOB sources ${PROJECT_SOURCE_DIR}/src/*.cc)
        file(GLOB headers ${PROJECT_SOURCE_DIR}/include/*.hh)

        include_directories(${PROJECT_SOURCE_DIR}/include ${Geant4_INCLUDE_DIR})

        add_executable(HPGeResponse HPGeResponse.cc ${sources} ${headers})
        target_link_libraries(HPGeResponse ${Geant4_LIBRARIES})
        """)


def _readme(det):
    return textwrap.dedent(f"""\
        # HPGe response

        Measures how this HPGe detector responds to monoenergetic gammas, one
        energy per run. Generated by the Geant4 Project Builder.

        ## Build

        ```
        mkdir build && cd build
        cmake ..
        cmake --build . --config Release
        ```

        ## Run one energy

        ```
        HPGeResponse 661.7 1000000 out_661.csv
        ```

        Writes a pulse-height histogram: energy deposited in the ACTIVE germanium,
        one row per non-empty bin. Divide counts by the event count in the header
        to get probability per emitted gamma.

        ## What is modelled

        - Germanium crystal {det['crystal_radius']*2:g} mm diameter,
          {det['crystal_length']:g} mm long, with a
          {det['bore_radius']*2:g} mm bore {det['bore_depth']:g} mm deep.
        - Dead layer {det['dead_layer_outer']:g} mm on the side and
          {det['dead_layer_front']:g} mm on the front face, as real germanium
          that is deliberately not scored.
        - Aluminium end cap {det['endcap_thickness']:g} mm with a
          {det['endcap_gap']:g} mm vacuum gap.
        - Sample: {det['sample_material']}, radius {det['sample_radius']:g} mm,
          height {det['sample_height']:g} mm, sitting {det['sample_distance']:g} mm
          above the end cap.
        - Physics: electromagnetic only ({det['em_physics']}), with atomic
          de-excitation enabled so germanium X-ray escape peaks appear.
        - Source: {'gammas from throughout the sample volume, so self-attenuation is included' if det['source_mode'] == 'volume' else 'point source on the detector axis'}.
        - Emission is isotropic over 4 pi, so the result is efficiency per emitted
          gamma, including solid angle.

        ## What is NOT modelled

        - Energy resolution. Geant4 reports energy deposited; Fano statistics and
          preamplifier noise are not simulated, so the full-energy peak here is
          one bin wide. Broadening is applied afterwards, in the analysis code,
          where it can be fitted to your real detector.
        - Charge collection effects, incomplete charge collection tails, and
          crystal-specific field non-uniformity.
        - True coincidence summing is included only implicitly: single gammas are
          fired one at a time, so cascade summing must be handled separately.

        ## Accuracy

        The dead layer dominates efficiency below about 100 keV. If you have not
        replaced the values above with your detector's measured ones, treat the
        low-energy end as indicative only.
        """)



# ---------------------------------------------------------------------------
# Self-check
# ---------------------------------------------------------------------------

_MEMBER_RE = re.compile(r'^\s*(?:static\s+|const\s+|mutable\s+)*'
                        r'[\w:]+(?:\s*<[^>]*>)?\s*[\*&]?\s+'
                        r'(f[A-Z]\w*)\s*(?:=[^;]*)?;', re.M)


def _declared_members(header_text):
    """Members of the class that has a body; forward declarations are skipped."""
    m = re.search(r'class\s+(\w+)\s*(?::[^{]*)?\{(.*)\n\};', header_text, re.S)
    if not m:
        return None, set()
    return m.group(1), set(_MEMBER_RE.findall(m.group(2)))


# Geant4 enum constants that look like member variables but are not. The naming
# convention for Geant4 enumerators collides with the one for class members.
G4_ENUM_NAMES = {
    "fUrgent", "fWaiting", "fPostpone", "fKill", "fSuspend",
    "fAlive", "fStopButAlive", "fStopAndKill", "fKillTrackAndSecondaries",
    "fSuspendAndWait", "fUndefined", "fGeomBoundary", "fWorldBoundary",
    "fUserDefinedLimit", "fExclusivelyForcedProc", "fAtRestDoItProc",
    "fAlongStepDoItProc", "fPostStepDoItProc", "fAnalysisManager",
}


def selfcheck(project_dir):
    """
    Verify every fXxx used in a source file is declared in its own header.

    This exists because the generator is edited by patching strings, and a
    replacement that silently fails to match leaves a .cc referring to a member
    the .hh never declares. That compiles nowhere and wastes a build cycle, so
    it is cheaper to catch here.
    """
    inc = os.path.join(project_dir, "include")
    src_dir = os.path.join(project_dir, "src")
    if not os.path.isdir(inc) or not os.path.isdir(src_dir):
        return []

    declared = {}
    for name in os.listdir(inc):
        if not name.endswith(".hh"):
            continue
        with open(os.path.join(inc, name), encoding="ascii", errors="replace") as f:
            cls, members = _declared_members(f.read())
        if cls:
            declared[cls] = members

    problems = []
    for name in sorted(os.listdir(src_dir)):
        if not name.endswith(".cc"):
            continue
        cls = name[:-3]                      # files are named after their class
        if cls not in declared:
            continue
        with open(os.path.join(src_dir, name), encoding="ascii",
                  errors="replace") as f:
            body = "\n".join(l for l in f.read().splitlines()
                             if not l.strip().startswith("//"))
        used = set(re.findall(r'\b(f[A-Z]\w*)\b', body)) - G4_ENUM_NAMES
        missing = sorted(used - declared[cls])
        if missing:
            problems.append(f"{name}: uses {', '.join(missing)} but "
                            f"{cls} does not declare them")
    return problems


def generate_response_project(det, outdir, project_name="HPGeResponse"):
    """
    Write the detector-response project. Returns (ok, messages).
    """
    errors = _validate(det)
    if errors:
        return False, errors

    project_dir = os.path.join(outdir, project_name)
    include_dir = os.path.join(project_dir, "include")
    src_dir = os.path.join(project_dir, "src")
    for d in (project_dir, include_dir, src_dir):
        os.makedirs(d, exist_ok=True)

    files = {
        os.path.join(project_dir, "CMakeLists.txt"): _cmakelists(),
        os.path.join(project_dir, "README.md"): _readme(det),
        os.path.join(project_dir, "HPGeResponse.cc"): _main_cc(det),
        os.path.join(include_dir, "HPGeDetector.hh"): _detector_hh(),
        os.path.join(src_dir, "HPGeDetector.cc"): _detector_cc(det),
        os.path.join(include_dir, "HPGePrimary.hh"): _primary_hh(),
        os.path.join(src_dir, "HPGePrimary.cc"): _primary_cc(det),
        os.path.join(include_dir, "HPGeRunAction.hh"): _run_action_hh(),
        os.path.join(src_dir, "HPGeRunAction.cc"): _run_action_cc(),
        os.path.join(include_dir, "HPGeEventAction.hh"): _event_action_hh(),
        os.path.join(src_dir, "HPGeEventAction.cc"): _event_action_cc(),
        os.path.join(include_dir, "HPGeStepping.hh"): _stepping_hh(),
        os.path.join(src_dir, "HPGeStepping.cc"): _stepping_cc(),
        os.path.join(include_dir, "HPGePhysics.hh"): _physics_hh(),
        os.path.join(src_dir, "HPGePhysics.cc"): _physics_cc(),
        os.path.join(include_dir, "HPGeActionInit.hh"): _action_init_hh(),
        os.path.join(src_dir, "HPGeActionInit.cc"): _action_init_cc(),
    }

    for path, content in files.items():
        safe = content.encode("ascii", "replace").decode("ascii")
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(safe)

    messages = [f"Generated {len(files)} files into: {project_dir}"]
    problems = selfcheck(project_dir)
    if problems:
        # A generator bug, not a user error. Fail loudly rather than let the
        # user discover it as a compiler error minutes later.
        return False, ["Generated sources are inconsistent:"] + problems
    return True, messages
