#include "RunAction.hh"
#include "G4Run.hh"
#include "G4SystemOfUnits.hh"
#include <iostream>
#include <iomanip>

void RunAction::BeginOfRunAction(const G4Run*)
{
  fTotalEdep = 0.;
  fVolumeEdep.clear();
  fVolumeEdep["Body"] = 0.;
  fCounts.clear();
  fTargetEvents = 0;
  fFirstTargetEvent = -1;
}

void RunAction::AddCounts(const std::map<G4String, G4int>& counts)
{
  for (const auto& kv : counts) {
    fCounts[kv.first] += kv.second;
  }
}

void RunAction::NotifyTargetFound(G4int eventID)
{
  ++fTargetEvents;
  if (fFirstTargetEvent < 0) fFirstTargetEvent = eventID;
}

void RunAction::EndOfRunAction(const G4Run* run)
{
  G4int nEvents = run->GetNumberOfEvent();
  if (nEvents == 0) return;

  std::cout << std::setprecision(17)
            << "\n--------------------- Run Summary ---------------------\n"
            << "  Events simulated : " << nEvents << "\n"
            << "  Total energy deposited in sensitive volume(s): "
            << fTotalEdep / MeV << " MeV\n"
            << "  Mean energy deposited per event: "
            << (fTotalEdep / nEvents) / MeV << " MeV\n";

  if (!fVolumeEdep.empty()) {
    std::cout << "  Energy deposited per volume (MeV):\n";
    for (const auto& kv : fVolumeEdep) {
      std::cout << "    VOL " << kv.first << " : "
                << kv.second / MeV << "\n";
    }
  }

  if (!fCounts.empty()) {
    std::cout << "  Particles produced (total over run):\n";
    for (const auto& kv : fCounts) {
      std::cout << "    " << kv.first << " : " << kv.second << "\n";
    }
  }


  std::cout << "---------------------------------------------------------\n";
}
