"""
g4nuclide.py - generates a Geant4 project that simulates whole decays.

Where g4hpge fires one gamma at a time, this puts the actual radioactive
nucleus in the sample and lets Geant4 decay it:

    NuclideResponse <Z> <A> <n_decays> <out.csv> [seed] [excitation_keV]

Everything a real decay does then happens in a single event, so the detector
records one pulse per decay - exactly as an amplifier does. That gets us, for
free and without any hand-entered decay data:

  * true coincidence summing, including the sum peaks and the depleted singles
  * partial-sum redistribution, which the analytic correction cannot do
  * positron annihilation, with the positron transported to where it stops
  * bremsstrahlung from beta particles
  * X-rays from atomic relaxation of the daughter
  * correct branching ratios, straight from Geant4's ENSDF-derived tables

The result is a pulse-height spectrum per decay for one nuclide. Multiply by
the number of decays from the activation calculation and sum over nuclides,
and you have the spectrum.

TWO THINGS THAT NEED CARE
-------------------------
1. Decay time. Geant4 samples the parent's decay from its half-life, so a
   Co-60 gamma is born around 10^8 seconds into the event. A fixed time cut
   would kill everything. The generated StackingAction therefore measures the
   coincidence window RELATIVE to the first decay, which is also what a real
   amplifier does.

2. Decay chains. We want the parent's decay, not its daughter's. Anything
   arriving more than one coincidence window after the first decay is dropped,
   which cleanly separates the prompt cascade from a later daughter decay.
"""

import os
import textwrap

import g4hpge

# ---------------------------------------------------------------------------
# Which nuclides to simulate
#
# Neutron capture on a stable isotope (Z, A) gives (Z, A+1). So the complete set
# of things an NAA sample can produce is generated from the table of stable
# isotopes, rather than typed out by hand.
#
# The decay library only needs Z and A. Half-life does not affect the shape of
# one decay's pulse-height spectrum - it only controls HOW MANY decays occur,
# which is the activation calculation's job. That is why this list can be broad
# without needing half-life data for every entry.
#
# Stable products are skipped automatically: they never decay, so simulating
# them would waste time and produce an empty spectrum.
# ---------------------------------------------------------------------------

STABLE_ISOTOPES = {
    "H": (1, 2), "He": (3, 4), "Li": (6, 7), "Be": (9,), "B": (10, 11),
    "C": (12, 13), "N": (14, 15), "O": (16, 17, 18), "F": (19,),
    "Ne": (20, 21, 22), "Na": (23,), "Mg": (24, 25, 26), "Al": (27,),
    "Si": (28, 29, 30), "P": (31,), "S": (32, 33, 34, 36), "Cl": (35, 37),
    "Ar": (36, 38, 40), "K": (39, 41), "Ca": (40, 42, 43, 44, 46, 48),
    "Sc": (45,), "Ti": (46, 47, 48, 49, 50), "V": (51,),
    "Cr": (50, 52, 53, 54), "Mn": (55,), "Fe": (54, 56, 57, 58), "Co": (59,),
    "Ni": (58, 60, 61, 62, 64), "Cu": (63, 65), "Zn": (64, 66, 67, 68, 70),
    "Ga": (69, 71), "Ge": (70, 72, 73, 74, 76), "As": (75,),
    "Se": (74, 76, 77, 78, 80, 82), "Br": (79, 81),
    "Kr": (78, 80, 82, 83, 84, 86), "Rb": (85, 87), "Sr": (84, 86, 87, 88),
    "Y": (89,), "Zr": (90, 91, 92, 94, 96), "Nb": (93,),
    "Mo": (92, 94, 95, 96, 97, 98, 100), "Ru": (96, 98, 99, 100, 101, 102, 104),
    "Rh": (103,), "Pd": (102, 104, 105, 106, 108, 110), "Ag": (107, 109),
    "Cd": (106, 108, 110, 111, 112, 113, 114, 116), "In": (113, 115),
    "Sn": (112, 114, 115, 116, 117, 118, 119, 120, 122, 124), "Sb": (121, 123),
    "Te": (120, 122, 123, 124, 125, 126, 128, 130), "I": (127,),
    "Xe": (124, 126, 128, 129, 130, 131, 132, 134, 136), "Cs": (133,),
    "Ba": (130, 132, 134, 135, 136, 137, 138), "La": (138, 139),
    "Ce": (136, 138, 140, 142), "Pr": (141,),
    "Nd": (142, 143, 144, 145, 146, 148, 150), "Sm": (144, 147, 148, 149, 150, 152, 154),
    "Eu": (151, 153), "Gd": (152, 154, 155, 156, 157, 158, 160), "Tb": (159,),
    "Dy": (156, 158, 160, 161, 162, 163, 164), "Ho": (165,),
    "Er": (162, 164, 166, 167, 168, 170), "Tm": (169,),
    "Yb": (168, 170, 171, 172, 173, 174, 176), "Lu": (175, 176),
    "Hf": (174, 176, 177, 178, 179, 180), "Ta": (180, 181),
    "W": (180, 182, 183, 184, 186), "Re": (185, 187),
    "Os": (184, 186, 187, 188, 189, 190, 192), "Ir": (191, 193),
    "Pt": (190, 192, 194, 195, 196, 198), "Au": (197,),
    "Hg": (196, 198, 199, 200, 201, 202, 204), "Tl": (203, 205),
    "Pb": (204, 206, 207, 208), "Bi": (209,), "Th": (232,), "U": (234, 235, 238),
}

# Metastable states that ARE the measured species for some elements. Capture
# populates both the ground state and the isomer, and for these the isomer is
# what a spectroscopist actually counts. Excitation energies in keV.
IMPORTANT_ISOMERS = [
    (47, 110, 117.59, "Ag-110m"),
    (49, 116, 127.27, "In-116m"),
    (48, 115, 181.0, "Cd-115m"),
    (77, 192, 168.14, "Ir-192m"),
    (52, 131, 182.25, "Te-131m"),
    (34, 77, 161.92, "Se-77m"),
    (80, 197, 299.0, "Hg-197m"),
    (30, 69, 438.64, "Zn-69m"),
    (32, 71, 198.4, "Ge-71m"),
    (56, 137, 661.66, "Ba-137m"),
]


def _symbol_for_z(z):
    import g4activation
    for sym, (zz, _name, _mass) in g4activation.ELEMENT_DATA.items():
        if zz == z:
            return sym
    return f"Z{z}"


def all_capture_products(include_isomers=True):
    """
    Every nuclide an (n,gamma) reaction on a natural element can make.

    Products that are themselves stable are dropped: they never decay, so a
    simulation of them is empty by construction.
    """
    import g4activation
    stable = {(g4activation.ELEMENT_DATA[sym][0], a)
              for sym, masses in STABLE_ISOTOPES.items()
              if sym in g4activation.ELEMENT_DATA
              for a in masses}

    out = []
    for sym, masses in sorted(STABLE_ISOTOPES.items()):
        if sym not in g4activation.ELEMENT_DATA:
            continue
        z = g4activation.ELEMENT_DATA[sym][0]
        for a in masses:
            product = a + 1
            if (z, product) in stable:
                continue                       # capture makes a stable nuclide
            out.append((z, product, 0.0, f"{sym}-{product}"))

    # Nuclides counted as the DAUGHTER of a short-lived capture product. U-238
    # captures to U-239 (23 min), which decays to Np-239 (2.4 d) - and Np-239 is
    # what a spectroscopist actually measures. Same for Th-232 -> Th-233 -> Pa-233.
    for z, a, label in ((93, 239, "Np-239"), (91, 233, "Pa-233")):
        if not any(n[0] == z and n[1] == a for n in out):
            out.append((z, a, 0.0, label))

    if include_isomers:
        seen = {(z, a, round(e, 2)) for z, a, e, _ in out}
        for z, a, e, label in IMPORTANT_ISOMERS:
            if (z, a, round(e, 2)) not in seen:
                out.append((z, a, e, label))

    out.sort(key=lambda n: (n[0], n[1], n[2]))
    return out


# The classic NAA set: what most laboratories actually report.
NAA_NUCLIDES = [
    (11, 24, 0.0, "Na-24"), (13, 28, 0.0, "Al-28"), (17, 38, 0.0, "Cl-38"),
    (19, 42, 0.0, "K-42"), (21, 46, 0.0, "Sc-46"), (22, 51, 0.0, "Ti-51"),
    (23, 52, 0.0, "V-52"), (24, 51, 0.0, "Cr-51"), (25, 56, 0.0, "Mn-56"),
    (26, 59, 0.0, "Fe-59"), (27, 60, 0.0, "Co-60"), (29, 64, 0.0, "Cu-64"),
    (30, 65, 0.0, "Zn-65"), (33, 76, 0.0, "As-76"), (35, 82, 0.0, "Br-82"),
    (51, 122, 0.0, "Sb-122"), (57, 140, 0.0, "La-140"), (62, 153, 0.0, "Sm-153"),
    (63, 152, 0.0, "Eu-152"), (74, 187, 0.0, "W-187"), (79, 198, 0.0, "Au-198"),
    (72, 181, 0.0, "Hf-181"), (91, 233, 0.0, "Pa-233"), (93, 239, 0.0, "Np-239"),
]

# Beyond the classic set: elements routinely determined by NAA in geological,
# biological and materials work.
EXTENDED_EXTRA = [
    (12, 27, 0.0, "Mg-27"), (16, 37, 0.0, "S-37"), (20, 49, 0.0, "Ca-49"),
    (28, 65, 0.0, "Ni-65"), (31, 72, 0.0, "Ga-72"), (32, 75, 0.0, "Ge-75"),
    (34, 75, 0.0, "Se-75"), (37, 86, 0.0, "Rb-86"), (38, 85, 0.0, "Sr-85"),
    (39, 90, 0.0, "Y-90"), (40, 95, 0.0, "Zr-95"), (41, 94, 0.0, "Nb-94"),
    (42, 99, 0.0, "Mo-99"), (44, 103, 0.0, "Ru-103"), (46, 109, 0.0, "Pd-109"),
    (47, 108, 0.0, "Ag-108"), (47, 110, 117.59, "Ag-110m"),
    (48, 115, 0.0, "Cd-115"), (49, 116, 127.27, "In-116m"),
    (50, 125, 0.0, "Sn-125"), (52, 131, 0.0, "Te-131"), (53, 128, 0.0, "I-128"),
    (55, 134, 0.0, "Cs-134"), (56, 131, 0.0, "Ba-131"), (56, 139, 0.0, "Ba-139"),
    (58, 141, 0.0, "Ce-141"), (58, 143, 0.0, "Ce-143"), (59, 142, 0.0, "Pr-142"),
    (60, 147, 0.0, "Nd-147"), (64, 153, 0.0, "Gd-153"), (64, 159, 0.0, "Gd-159"),
    (65, 160, 0.0, "Tb-160"), (66, 165, 0.0, "Dy-165"), (67, 166, 0.0, "Ho-166"),
    (68, 171, 0.0, "Er-171"), (69, 170, 0.0, "Tm-170"), (70, 175, 0.0, "Yb-175"),
    (71, 176, 0.0, "Lu-176"), (71, 177, 0.0, "Lu-177"), (73, 182, 0.0, "Ta-182"),
    (75, 186, 0.0, "Re-186"), (75, 188, 0.0, "Re-188"), (76, 191, 0.0, "Os-191"),
    (77, 192, 0.0, "Ir-192"), (77, 194, 0.0, "Ir-194"), (78, 197, 0.0, "Pt-197"),
    (80, 197, 0.0, "Hg-197"), (80, 203, 0.0, "Hg-203"), (81, 204, 0.0, "Tl-204"),
    (82, 209, 0.0, "Pb-209"), (83, 210, 0.0, "Bi-210"),
]


def nuclide_set(name="naa"):
    """
    name: "naa" (24), "extended" (~75), or "all" (every capture product).
    """
    if name == "naa":
        return list(NAA_NUCLIDES)
    if name == "extended":
        seen = {(z, a, round(e, 2)) for z, a, e, _ in NAA_NUCLIDES}
        out = list(NAA_NUCLIDES)
        for n in EXTENDED_EXTRA:
            if (n[0], n[1], round(n[2], 2)) not in seen:
                out.append(n)
        out.sort(key=lambda n: (n[0], n[1], n[2]))
        return out
    if name == "all":
        return all_capture_products()
    raise ValueError(f"unknown nuclide set: {name}")


def default_config():
    cfg = g4hpge.default_detector()
    cfg.update({
        # A shaping amplifier integrates over microseconds. Anything arriving
        # inside that window after the first decay is part of the same pulse.
        # Typical HPGe shaping times are 2-12 us; 6 us is a common setting.
        "coincidence_window_us": 6.0,
        # Track the parent decay only. Raising this lets daughters contribute,
        # which is right for a chain in secular equilibrium and wrong for a
        # freshly irradiated sample.
        "follow_chain": False,
    })
    return cfg


# ---------------------------------------------------------------------------
# C++ sources specific to whole-decay simulation
# ---------------------------------------------------------------------------

def _primary_hh():
    return textwrap.dedent("""\
        #ifndef NUC_PRIMARY_HH
        #define NUC_PRIMARY_HH

        #include "G4VUserPrimaryGeneratorAction.hh"
        #include "globals.hh"

        class G4ParticleGun;
        class G4Event;

        /// Places one radioactive nucleus, at rest, somewhere in the sample.
        class NucPrimary : public G4VUserPrimaryGeneratorAction
        {
          public:
            NucPrimary(G4int z, G4int a, G4double excitation_keV);
            ~NucPrimary() override;

            void GeneratePrimaries(G4Event* event) override;

          private:
            G4int fZ;
            G4int fA;
            G4double fExcitation;
            G4ParticleGun* fGun = nullptr;
        };

        #endif
        """)


def _primary_cc():
    return textwrap.dedent("""\
        #include "NucPrimary.hh"
        #include "HPGeDetector.hh"
        #include "G4ParticleGun.hh"
        #include "G4IonTable.hh"
        #include "G4ParticleDefinition.hh"
        #include "G4SystemOfUnits.hh"
        #include "G4PhysicalConstants.hh"
        #include "Randomize.hh"
        #include "G4Event.hh"
        #include <cmath>

        NucPrimary::NucPrimary(G4int z, G4int a, G4double excitation_keV)
          : fZ(z), fA(a), fExcitation(excitation_keV)
        {
          fGun = new G4ParticleGun(1);
          fGun->SetParticleEnergy(0.*keV);          // the nucleus is at rest
          fGun->SetParticleMomentumDirection(G4ThreeVector(0., 0., 1.));
        }

        NucPrimary::~NucPrimary()
        {
          delete fGun;
        }

        void NucPrimary::GeneratePrimaries(G4Event* event)
        {
          // The ion table is not populated until physics is built, so the ion
          // has to be looked up here rather than in the constructor.
          if (fGun->GetParticleDefinition() == nullptr ||
              fGun->GetParticleDefinition()->GetParticleName() == "geantino") {
            G4ParticleDefinition* ion =
                G4IonTable::GetIonTable()->GetIon(fZ, fA, fExcitation*keV);
            fGun->SetParticleDefinition(ion);
            fGun->SetParticleCharge(0.);            // neutral atom
          }

          // Uniform through the sample volume, as the activation product would
          // be. Sampling r as sqrt(uniform) gives a flat areal density.
          const G4double rmax = HPGeDetector::SampleRadius();
          const G4double h    = HPGeDetector::SampleHeight();
          const G4double zc   = HPGeDetector::SampleCentreZ();

          const G4double r   = rmax * std::sqrt(G4UniformRand());
          const G4double phi = 2.*CLHEP::pi * G4UniformRand();
          const G4double z   = zc + h * (G4UniformRand() - 0.5);
          fGun->SetParticlePosition(
              G4ThreeVector(r*std::cos(phi), r*std::sin(phi), z));

          fGun->GeneratePrimaryVertex(event);
        }
        """)


def _stacking_hh():
    return textwrap.dedent("""\
        #ifndef NUC_STACKING_HH
        #define NUC_STACKING_HH

        #include "G4UserStackingAction.hh"
        #include "globals.hh"

        /// Enforces the coincidence window.
        ///
        /// Geant4 samples the parent's decay from its half-life, so the first
        /// secondary can appear billions of seconds into the event. The window
        /// is therefore measured from that first decay, not from time zero -
        /// which is also how a real amplifier behaves: it starts integrating
        /// when the first charge arrives.
        class NucStacking : public G4UserStackingAction
        {
          public:
            explicit NucStacking(G4double window_ns);
            ~NucStacking() override = default;

            G4ClassificationOfNewTrack ClassifyNewTrack(const G4Track* track) override;
            void NewStage() override {}
            void PrepareNewEvent() override;

            G4int LateTracks() const { return fLate; }

          private:
            G4double fWindow;
            G4double fT0 = -1.;
            G4int fLate = 0;
        };

        #endif
        """)


def _stacking_cc():
    return textwrap.dedent("""\
        #include "NucStacking.hh"
        #include "G4Track.hh"
        #include "G4ParticleDefinition.hh"
        #include "G4IonTable.hh"

        NucStacking::NucStacking(G4double window_ns) : fWindow(window_ns) {}

        void NucStacking::PrepareNewEvent()
        {
          fT0 = -1.;
        }

        G4ClassificationOfNewTrack
        NucStacking::ClassifyNewTrack(const G4Track* track)
        {
          // The primary ion itself carries no useful time information.
          if (track->GetParentID() == 0) return fUrgent;

          const G4double t = track->GetGlobalTime();

          // First secondary defines when this decay happened.
          if (fT0 < 0.) fT0 = t;

          if (t - fT0 > fWindow) {
            // Arrived too late to be part of the same pulse. In a real
            // measurement this would be a separate count, usually from a
            // daughter decaying much later.
            ++fLate;
            return fKill;
          }
          return fUrgent;
        }
        """)


def _run_action_hh():
    return textwrap.dedent("""\
        #ifndef NUC_RUN_ACTION_HH
        #define NUC_RUN_ACTION_HH

        #include "G4UserRunAction.hh"
        #include "globals.hh"
        #include <vector>
        #include <string>

        class G4Run;

        class NucRunAction : public G4UserRunAction
        {
          public:
            NucRunAction(const std::string& label, G4int z, G4int a,
                         const std::string& outfile, G4double binWidth_keV,
                         G4double emax_keV, G4double window_us,
                         const std::string& geometryTag);
            ~NucRunAction() override = default;

            void BeginOfRunAction(const G4Run*) override;
            void EndOfRunAction(const G4Run*) override;

            void FillDeposit(G4double edep_keV);

          private:
            std::string fLabel;
            G4int fZ;
            G4int fA;
            std::string fOut;
            G4double fBin;
            G4double fEmax;
            G4double fWindow;
            std::string fTag;
            std::vector<long> fCounts;
            long fOverflow = 0;
            long fEmpty = 0;
        };

        #endif
        """)


def _run_action_cc():
    return textwrap.dedent("""\
        #include "NucRunAction.hh"
        #include "G4Run.hh"
        #include "G4SystemOfUnits.hh"
        #include <fstream>
        #include <iostream>
        #include <iomanip>
        #include <algorithm>

        NucRunAction::NucRunAction(const std::string& label, G4int z, G4int a,
                                   const std::string& outfile, G4double binWidth_keV,
                                   G4double emax_keV, G4double window_us,
                                   const std::string& geometryTag)
          : fLabel(label), fZ(z), fA(a), fOut(outfile), fBin(binWidth_keV),
            fEmax(emax_keV), fWindow(window_us), fTag(geometryTag)
        {
          const size_t nbins = static_cast<size_t>(emax_keV / binWidth_keV + 0.5);
          fCounts.assign(nbins, 0);
        }

        void NucRunAction::BeginOfRunAction(const G4Run*)
        {
          std::fill(fCounts.begin(), fCounts.end(), 0);
          fOverflow = 0;
          fEmpty = 0;
        }

        void NucRunAction::FillDeposit(G4double edep_keV)
        {
          if (edep_keV <= 0.) { ++fEmpty; return; }
          const size_t bin = static_cast<size_t>(edep_keV / fBin);
          if (bin >= fCounts.size()) { ++fOverflow; return; }
          ++fCounts[bin];
        }

        void NucRunAction::EndOfRunAction(const G4Run* run)
        {
          const G4int nDecays = run->GetNumberOfEvent();
          std::ofstream f(fOut.c_str());
          if (!f) {
            std::cerr << "ERROR: cannot write " << fOut << std::endl;
            return;
          }
          f << "# nuclide," << fLabel << "\\n";
          f << "# z," << fZ << "\\n";
          f << "# a," << fA << "\\n";
          f << "# decays," << nDecays << "\\n";
          f << "# bin_width_keV," << fBin << "\\n";
          f << "# emax_keV," << fEmax << "\\n";
          f << "# coincidence_window_us," << fWindow << "\\n";
          f << "# empty_events," << fEmpty << "\\n";
          f << "# overflow_events," << fOverflow << "\\n";
          f << "# geometry_tag," << fTag << "\\n";
          f << "bin,edep_keV,counts\\n";
          for (size_t i = 0; i < fCounts.size(); ++i) {
            if (fCounts[i] == 0) continue;
            f << i << "," << (i + 0.5) * fBin << "," << fCounts[i] << "\\n";
          }
          f.close();

          long total = 0;
          for (size_t i = 0; i < fCounts.size(); ++i) total += fCounts[i];
          std::cout << fLabel << ": " << nDecays << " decays, " << total
                    << " with deposit, wrote " << fOut << std::endl;
        }
        """)


def _event_action_hh():
    return textwrap.dedent("""\
        #ifndef NUC_EVENT_ACTION_HH
        #define NUC_EVENT_ACTION_HH

        #include "G4UserEventAction.hh"
        #include "globals.hh"

        class NucRunAction;

        class NucEventAction : public G4UserEventAction
        {
          public:
            explicit NucEventAction(NucRunAction* runAction);
            ~NucEventAction() override = default;

            void BeginOfEventAction(const G4Event*) override;
            void EndOfEventAction(const G4Event*) override;

            void Add(G4double edep) { fEdep += edep; }

          private:
            NucRunAction* fRun = nullptr;
            G4double fEdep = 0.;
        };

        #endif
        """)


def _event_action_cc():
    return textwrap.dedent("""\
        #include "NucEventAction.hh"
        #include "NucRunAction.hh"
        #include "G4SystemOfUnits.hh"

        NucEventAction::NucEventAction(NucRunAction* runAction) : fRun(runAction) {}

        void NucEventAction::BeginOfEventAction(const G4Event*)
        {
          fEdep = 0.;
        }

        void NucEventAction::EndOfEventAction(const G4Event*)
        {
          // One decay is one pulse. Every gamma, X-ray, beta and annihilation
          // photon from this decay that landed in the active volume within the
          // coincidence window is summed here - which is precisely what makes
          // coincidence summing appear without being modelled by hand.
          fRun->FillDeposit(fEdep / keV);
        }
        """)


def _stepping_hh():
    return textwrap.dedent("""\
        #ifndef NUC_STEPPING_HH
        #define NUC_STEPPING_HH

        #include "G4UserSteppingAction.hh"
        #include "globals.hh"

        class NucEventAction;

        class NucStepping : public G4UserSteppingAction
        {
          public:
            explicit NucStepping(NucEventAction* ea);
            ~NucStepping() override = default;

            void UserSteppingAction(const G4Step* step) override;

          private:
            NucEventAction* fEvent = nullptr;
        };

        #endif
        """)


def _stepping_cc():
    return textwrap.dedent("""\
        #include "NucStepping.hh"
        #include "NucEventAction.hh"
        #include "HPGeDetector.hh"
        #include "G4Step.hh"
        #include "G4LogicalVolume.hh"

        NucStepping::NucStepping(NucEventAction* ea) : fEvent(ea) {}

        void NucStepping::UserSteppingAction(const G4Step* step)
        {
          if (step->GetPreStepPoint()->GetTouchableHandle()->GetVolume()
                  ->GetLogicalVolume() != HPGeDetector::GetActiveVolume()) {
            return;
          }
          const G4double edep = step->GetTotalEnergyDeposit();
          if (edep > 0.) fEvent->Add(edep);
        }
        """)


def _action_init_hh():
    return textwrap.dedent("""\
        #ifndef NUC_ACTION_INIT_HH
        #define NUC_ACTION_INIT_HH

        #include "G4VUserActionInitialization.hh"
        #include "globals.hh"
        #include <string>

        class NucActionInit : public G4VUserActionInitialization
        {
          public:
            NucActionInit(const std::string& label, G4int z, G4int a,
                          G4double excitation_keV, const std::string& outfile,
                          G4double bin_keV, G4double emax_keV,
                          G4double window_us, const std::string& geometryTag);
            ~NucActionInit() override = default;

            void Build() const override;

          private:
            std::string fLabel;
            G4int fZ;
            G4int fA;
            G4double fExcitation;
            std::string fOut;
            G4double fBin;
            G4double fEmax;
            G4double fWindow;
            std::string fTag;
        };

        #endif
        """)


def _action_init_cc():
    return textwrap.dedent("""\
        #include "NucActionInit.hh"
        #include "NucPrimary.hh"
        #include "NucRunAction.hh"
        #include "NucEventAction.hh"
        #include "NucStepping.hh"
        #include "NucStacking.hh"
        #include "G4SystemOfUnits.hh"

        NucActionInit::NucActionInit(const std::string& label, G4int z, G4int a,
                                     G4double excitation_keV,
                                     const std::string& outfile,
                                     G4double bin_keV, G4double emax_keV,
                                     G4double window_us,
                                     const std::string& geometryTag)
          : fLabel(label), fZ(z), fA(a), fExcitation(excitation_keV), fOut(outfile),
            fBin(bin_keV), fEmax(emax_keV), fWindow(window_us), fTag(geometryTag) {}

        void NucActionInit::Build() const
        {
          SetUserAction(new NucPrimary(fZ, fA, fExcitation));

          auto* runAction = new NucRunAction(fLabel, fZ, fA, fOut, fBin, fEmax,
                                             fWindow, fTag);
          SetUserAction(runAction);

          auto* eventAction = new NucEventAction(runAction);
          SetUserAction(eventAction);

          SetUserAction(new NucStepping(eventAction));
          SetUserAction(new NucStacking(fWindow * microsecond));
        }
        """)


def _physics_hh():
    return textwrap.dedent("""\
        #ifndef NUC_PHYSICS_HH
        #define NUC_PHYSICS_HH

        #include "G4VModularPhysicsList.hh"
        #include "globals.hh"

        /// Electromagnetic physics plus radioactive decay.
        ///
        /// The decay physics is what makes this work: Geant4 carries ENSDF-derived
        /// decay tables, so registering it means the cascade structure, branching
        /// ratios, conversion electrons and X-rays all come from evaluated data
        /// rather than from anything typed in by hand.
        class NucPhysics : public G4VModularPhysicsList
        {
          public:
            NucPhysics(const G4String& emOption, G4double defaultCut);
            ~NucPhysics() override = default;
        };

        #endif
        """)


def _physics_cc():
    return textwrap.dedent("""\
        #include "NucPhysics.hh"
        #include "G4EmStandardPhysics_option4.hh"
        #include "G4EmLivermorePhysics.hh"
        #include "G4EmPenelopePhysics.hh"
        #include "G4DecayPhysics.hh"
        #include "G4RadioactiveDecayPhysics.hh"
        #include "G4EmParameters.hh"
        #include "G4SystemOfUnits.hh"

        NucPhysics::NucPhysics(const G4String& emOption, G4double defaultCut)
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
          RegisterPhysics(new G4RadioactiveDecayPhysics());

          G4EmParameters* em = G4EmParameters::Instance();
          em->SetFluo(true);        // daughter X-rays are part of the pulse
          em->SetAuger(true);
          em->SetPixe(false);
          em->SetLowestElectronEnergy(100.*eV);

          SetDefaultCutValue(defaultCut);
        }
        """)


def _main_cc(cfg):
    return textwrap.dedent(f"""\
        // NuclideResponse.cc - simulates whole decays of one nuclide.
        //
        //   NuclideResponse <label> <Z> <A> <n_decays> <out.csv> [seed] [excit_keV]
        //
        // Writes a pulse-height histogram: energy deposited in the active
        // germanium per decay, with every particle from that decay summed into
        // one pulse. Divide counts by n_decays for probability per decay.

        #include "G4RunManagerFactory.hh"
        #include "G4UImanager.hh"
        #include "G4SystemOfUnits.hh"
        #include "Randomize.hh"
        #include "HPGeDetector.hh"
        #include "NucPhysics.hh"
        #include "NucActionInit.hh"
        #include <iostream>
        #include <cstdlib>
        #include <string>

        int main(int argc, char** argv)
        {{
          if (argc < 6) {{
            std::cerr << "usage: NuclideResponse <label> <Z> <A> <n_decays> "
                      << "<out.csv> [seed] [excitation_keV]\\n";
            return 2;
          }}
          const std::string label = argv[1];
          const int    z       = std::atoi(argv[2]);
          const int    a       = std::atoi(argv[3]);
          const long   nDecays = std::atol(argv[4]);
          const std::string out = argv[5];
          const long   seed    = (argc > 6) ? std::atol(argv[6]) : 12345L;
          const double excit   = (argc > 7) ? std::atof(argv[7]) : 0.0;

          if (z <= 0 || a <= 0 || nDecays <= 0) {{
            std::cerr << "ERROR: Z, A and decay count must be positive.\\n";
            return 2;
          }}

          CLHEP::HepRandom::setTheSeed(seed);

          auto* runManager =
              G4RunManagerFactory::CreateRunManager(G4RunManagerType::Serial);

          runManager->SetUserInitialization(new HPGeDetector());
          runManager->SetUserInitialization(
              new NucPhysics("{cfg['em_physics']}", {cfg['range_cut_mm']}*mm));
          runManager->SetUserInitialization(
              new NucActionInit(label, z, a, excit, out,
                                {cfg['bin_kev']}, {cfg['emax_kev']},
                                {cfg['coincidence_window_us']},
                                "{g4hpge.geometry_fingerprint(cfg)}"));

          G4UImanager* ui = G4UImanager::GetUIpointer();
          ui->ApplyCommand("/run/verbose 0");
          ui->ApplyCommand("/event/verbose 0");
          ui->ApplyCommand("/tracking/verbose 0");
          ui->ApplyCommand("/process/had/verbose 0");
          ui->ApplyCommand("/run/initialize");

          // Without this, Geant4 refuses to decay anything with a half-life
          // above its default threshold - which would silently skip Co-60
          // (5.3 y) and Eu-152 (13.5 y) entirely.
          ui->ApplyCommand("/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+30 year");
          // Analogue mode: decay times sampled properly, no variance reduction.
          ui->ApplyCommand("/process/had/rdm/analogueMC true");

          runManager->BeamOn(nDecays);

          delete runManager;
          return 0;
        }}
        """)


def _cmakelists():
    return textwrap.dedent("""\
        cmake_minimum_required(VERSION 3.16...3.27)
        project(NuclideResponse)

        find_package(Geant4 REQUIRED)
        include(${Geant4_USE_FILE})

        file(GLOB sources ${PROJECT_SOURCE_DIR}/src/*.cc)
        file(GLOB headers ${PROJECT_SOURCE_DIR}/include/*.hh)

        include_directories(${PROJECT_SOURCE_DIR}/include ${Geant4_INCLUDE_DIR})

        add_executable(NuclideResponse NuclideResponse.cc ${sources} ${headers})
        target_link_libraries(NuclideResponse ${Geant4_LIBRARIES})
        """)


def _readme(cfg):
    return textwrap.dedent(f"""\
        # Nuclide response

        Simulates whole radioactive decays inside the sample and records what the
        detector sees, one pulse per decay.

        ## Build and run

        ```
        mkdir build && cd build
        cmake ..
        cmake --build . --config Release
        NuclideResponse Co-60 27 60 200000 co60.csv
        ```

        ## Why this differs from the gamma-by-gamma sweep

        Firing one gamma at a time measures the detector's response to a photon.
        It cannot show coincidence summing, because summing needs two photons
        from the SAME decay arriving together.

        Here the nucleus decays inside the sample, so everything it emits - gammas,
        conversion electrons, betas, annihilation photons, daughter X-rays - is
        transported in one event and summed into one pulse. Coincidence summing
        then appears on its own, with the correct sum peaks and depleted singles,
        and no cascade data has to be supplied by hand.

        ## Coincidence window

        Set to {cfg['coincidence_window_us']} us, measured from the first decay
        product rather than from time zero. Geant4 samples the parent decay from
        its half-life, so a Co-60 gamma is born about 10^8 seconds into the event;
        timing from the first emission is both necessary and physically right,
        since an amplifier starts integrating when charge first arrives.

        Anything arriving later than the window is dropped. For a freshly
        irradiated sample that correctly excludes daughter decays, which happen
        much later and are separate counts.

        ## What still is not included

        - Angular correlation between cascade members. Geant4's radioactive decay
          emits them isotropically, which shifts summing by a few percent.
        - Random summing between unrelated decays. That depends on count rate and
          is applied afterwards, in the spectrum synthesis.
        - Energy resolution, as always: this is energy deposited, not pulse height.
        """)


def generate_nuclide_project(cfg, outdir, project_name="NuclideResponse"):
    """Write the whole-decay simulation project. Returns (ok, messages)."""
    errors = g4hpge._validate(cfg)
    if float(cfg.get("coincidence_window_us", 0)) <= 0:
        errors.append("Coincidence window must be positive.")
    if errors:
        return False, errors

    project_dir = os.path.join(outdir, project_name)
    include_dir = os.path.join(project_dir, "include")
    src_dir = os.path.join(project_dir, "src")
    for d in (project_dir, include_dir, src_dir):
        os.makedirs(d, exist_ok=True)

    files = {
        os.path.join(project_dir, "CMakeLists.txt"): _cmakelists(),
        os.path.join(project_dir, "README.md"): _readme(cfg),
        os.path.join(project_dir, "NuclideResponse.cc"): _main_cc(cfg),
        # Geometry is shared with the gamma sweep, so both measure the same
        # detector and their results can be compared directly.
        os.path.join(include_dir, "HPGeDetector.hh"): g4hpge._detector_hh(),
        os.path.join(src_dir, "HPGeDetector.cc"): g4hpge._detector_cc(cfg),
        os.path.join(include_dir, "NucPhysics.hh"): _physics_hh(),
        os.path.join(src_dir, "NucPhysics.cc"): _physics_cc(),
        os.path.join(include_dir, "NucPrimary.hh"): _primary_hh(),
        os.path.join(src_dir, "NucPrimary.cc"): _primary_cc(),
        os.path.join(include_dir, "NucStacking.hh"): _stacking_hh(),
        os.path.join(src_dir, "NucStacking.cc"): _stacking_cc(),
        os.path.join(include_dir, "NucRunAction.hh"): _run_action_hh(),
        os.path.join(src_dir, "NucRunAction.cc"): _run_action_cc(),
        os.path.join(include_dir, "NucEventAction.hh"): _event_action_hh(),
        os.path.join(src_dir, "NucEventAction.cc"): _event_action_cc(),
        os.path.join(include_dir, "NucStepping.hh"): _stepping_hh(),
        os.path.join(src_dir, "NucStepping.cc"): _stepping_cc(),
        os.path.join(include_dir, "NucActionInit.hh"): _action_init_hh(),
        os.path.join(src_dir, "NucActionInit.cc"): _action_init_cc(),
    }

    for path, content in files.items():
        safe = content.encode("ascii", "replace").decode("ascii")
        with open(path, "w", encoding="ascii", newline="\n") as f:
            f.write(safe)

    problems = g4hpge.selfcheck(project_dir)
    if problems:
        return False, ["Generated sources are inconsistent:"] + problems
    return True, [f"Generated {len(files)} files into: {project_dir}"]
