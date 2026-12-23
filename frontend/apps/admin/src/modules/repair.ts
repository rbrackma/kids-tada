// Where in Admin each module is set up (ADR-0078). A module with a problem always leads there: from
// « Modules », and from the child it concerns. The third part is a folded block, which opens.
const REPAIR: Record<string, string> = {
  'kids-tada-school-pronote': '#homework/school',
  'kids-tada-school-schulmanager': '#homework/school',
  'kids-tada-scanner-scansnap': '#documents/scans',
  'kids-tada-scanner-classifier': '#documents/scans',
  'kids-tada-storage': '#documents/files',
  'kids-tada-familylink': '#family/screen/familylink',
  'kids-tada-steam': '#family/screen/steam',
  'kids-tada-familysafety': '#family/screen/family-safety',
}

// These are put right on the NAS, not in Admin: the card shows the commands and the guide instead.
const ON_THE_NAS = ['scanner_stuck', 'scan_failed', 'scan_dir_missing', 'storage_root_missing']

export function repairAddress(container: string): string | undefined {
  return REPAIR[container]
}

export function repairedInAdmin(container: string, code: string | undefined): boolean {
  return container in REPAIR && !(code && ON_THE_NAS.includes(code))
}
