import type { HomeAssistant } from "./types";

const en = {
  // Shared
  loading: "Loading TREK…",
  noAccount: "No TREK account found. Add the TREK integration first.",
  chooseAccount:
    "Several TREK accounts are set up. Choose one in the card editor.",
  accountNotFound:
    "The selected TREK account no longer exists. Choose another one in the card editor.",
  unavailable: "TREK is unavailable. Showing nothing until it is back.",
  // Trip card
  tripTitle: "Trip",
  currentTrip: "Current trip",
  nextTrip: "Next trip",
  noTrip: "No trips planned",
  noTripHint: "Plan your next adventure in TREK.",
  sinceLastTrip: (n: number, trip: string) =>
    n === 1 ? `1 day since ${trip}` : `${n} days since ${trip}`,
  today: "Today",
  tomorrow: "Tomorrow",
  inDays: (n: number) => `In ${n} days`,
  dayOf: (day: number, total: number) => `Day ${day} of ${total}`,
  tripProgress: "Trip progress",
  departure: "Departure",
  return: "Return",
  budget: "Budget",
  nextBooking: "Next booking",
  // Bookings card
  bookingsTitle: "Upcoming bookings",
  noBookings: (days: number) => `No bookings in the next ${days} days.`,
  bookingsError: "Could not load bookings from the TREK calendar.",
  bookingsStale:
    "Could not refresh bookings from the TREK calendar. Showing the last loaded bookings.",
  allDay: "All day",
  noCalendar: "This TREK account has no trips calendar.",
  // Stats card
  statsTitle: "Travel statistics",
  noStats: "No travel statistics for this TREK account.",
  stats: {
    total_trips: "Trips",
    countries_visited: "Countries",
    cities_visited: "Cities",
    places_visited: "Places",
    days_travelled: "Days",
    distance_travelled: "Distance",
    bucket_list: "Bucket list",
  },
  // Packing card
  packingTitle: "Packing and to-dos",
  packing: "Packing",
  todos: "To-dos",
  packedOf: (done: number, total: number) => `${done} of ${total} packed`,
  doneOf: (done: number, total: number) => `${done} of ${total} done`,
  openCount: (n: number) => (n === 1 ? "1 open" : `${n} open`),
  toPack: "Still to pack",
  openTodos: "Open to-dos",
  allPacked: "Everything is packed.",
  allDone: "All to-dos are done.",
  due: "Due",
  more: (n: number) => `and ${n} more`,
  needsOAuth:
    "Packing list and to-dos need TREK sign-in with OAuth. Entries that use an API key cannot read them.",
  itemsError: "Could not load the list items.",
  // Map card
  mapTitle: "Trip map",
  noMapTrip: "No current or upcoming trip to show on the map.",
  noMapPlaces: "This trip has no places with a location yet.",
  mapError:
    "Could not load the trip map. Check that the TREK integration is loaded and up to date.",
  mapUnavailable: "The Home Assistant map could not be loaded.",
  transportNeedsOAuth:
    "Flights and trains need TREK sign-in with OAuth to show on the map.",
  day: (n: number) => `Day ${n}`,
  mapLegend: "Days on the map",
  stay: "Stay",
  idea: "Idea",
  openInTrek: "Open in TREK",
  close: "Close",
  // Booking types
  types: {
    flight: "Flight",
    train: "Train",
    bus: "Bus",
    car: "Car",
    ferry: "Ferry",
    cruise: "Cruise",
    hotel: "Hotel",
    restaurant: "Restaurant",
    event: "Event",
    tour: "Tour",
    activity: "Activity",
    check_in: "Check-in",
    check_out: "Check-out",
    other: "Booking",
  } as Record<string, string>,
  // Editor
  account: "TREK account",
  automatic: "Automatic (only account)",
  title: "Title",
  days: "Days ahead",
  maxItems: "Maximum items",
  showIdeas: "Show ideas (unplanned places)",
  showTransport: "Show flights and trains",
  themeMode: "Map theme",
  themeAuto: "Follow the theme",
  themeLight: "Light",
  themeDark: "Dark",
  people: "People on the map",
  editorHelp:
    "The card finds its entities through the TREK device. Deleting the title text hides the header. The cards are read-only.",
  // Strategy
  dashboardTitle: "Travel",
  statistics: "Statistics",
  calendar: "Calendar",
  strategyName: "TREK",
  strategyDescription:
    "Trips, a trip map, bookings, packing and travel statistics for each TREK account.",
};

export type Strings = typeof en;

const nl: Strings = {
  loading: "TREK laden…",
  noAccount: "Geen TREK-account gevonden. Voeg eerst de TREK-integratie toe.",
  chooseAccount:
    "Er zijn meerdere TREK-accounts ingesteld. Kies er een in de kaarteditor.",
  accountNotFound:
    "Het gekozen TREK-account bestaat niet meer. Kies een ander account in de kaarteditor.",
  unavailable:
    "TREK is niet beschikbaar. Er wordt niets getoond tot het terug is.",
  tripTitle: "Reis",
  currentTrip: "Huidige reis",
  nextTrip: "Volgende reis",
  noTrip: "Geen reizen gepland",
  noTripHint: "Plan je volgende avontuur in TREK.",
  sinceLastTrip: (n: number, trip: string) =>
    n === 1 ? `1 dag sinds ${trip}` : `${n} dagen sinds ${trip}`,
  today: "Vandaag",
  tomorrow: "Morgen",
  inDays: (n: number) => `Over ${n} dagen`,
  dayOf: (day: number, total: number) => `Dag ${day} van ${total}`,
  tripProgress: "Voortgang van de reis",
  departure: "Vertrek",
  return: "Terugkeer",
  budget: "Budget",
  nextBooking: "Volgende boeking",
  bookingsTitle: "Komende boekingen",
  noBookings: (days: number) => `Geen boekingen in de komende ${days} dagen.`,
  bookingsError: "Boekingen uit de TREK-agenda konden niet worden geladen.",
  bookingsStale:
    "Boekingen uit de TREK-agenda konden niet worden vernieuwd. De laatst geladen boekingen worden getoond.",
  allDay: "Hele dag",
  noCalendar: "Dit TREK-account heeft geen reisagenda.",
  statsTitle: "Reisstatistieken",
  noStats: "Geen reisstatistieken voor dit TREK-account.",
  stats: {
    total_trips: "Reizen",
    countries_visited: "Landen",
    cities_visited: "Steden",
    places_visited: "Plaatsen",
    days_travelled: "Dagen",
    distance_travelled: "Afstand",
    bucket_list: "Bucketlist",
  },
  packingTitle: "Inpakken en taken",
  packing: "Inpakken",
  todos: "Taken",
  packedOf: (done: number, total: number) => `${done} van ${total} ingepakt`,
  doneOf: (done: number, total: number) => `${done} van ${total} klaar`,
  openCount: (n: number) => `${n} open`,
  toPack: "Nog inpakken",
  openTodos: "Open taken",
  allPacked: "Alles is ingepakt.",
  allDone: "Alle taken zijn klaar.",
  due: "Uiterlijk",
  more: (n: number) => `en nog ${n}`,
  needsOAuth:
    "De paklijst en taken vereisen aanmelden bij TREK met OAuth. Items met een API-sleutel kunnen ze niet lezen.",
  itemsError: "De items van de lijst konden niet worden geladen.",
  mapTitle: "Reiskaart",
  noMapTrip: "Geen huidige of komende reis om op de kaart te tonen.",
  noMapPlaces: "Deze reis heeft nog geen plaatsen met een locatie.",
  mapError:
    "De reiskaart kon niet worden geladen. Controleer of de TREK-integratie geladen en bijgewerkt is.",
  mapUnavailable: "De kaart van Home Assistant kon niet worden geladen.",
  transportNeedsOAuth:
    "Vluchten en treinen verschijnen alleen op de kaart als je bij TREK aanmeldt met OAuth.",
  day: (n: number) => `Dag ${n}`,
  mapLegend: "Dagen op de kaart",
  stay: "Verblijf",
  idea: "Idee",
  openInTrek: "Openen in TREK",
  close: "Sluiten",
  types: {
    flight: "Vlucht",
    train: "Trein",
    bus: "Bus",
    car: "Auto",
    ferry: "Veerboot",
    cruise: "Cruise",
    hotel: "Hotel",
    restaurant: "Restaurant",
    event: "Evenement",
    tour: "Rondleiding",
    activity: "Activiteit",
    check_in: "Inchecken",
    check_out: "Uitchecken",
    other: "Boeking",
  },
  account: "TREK-account",
  automatic: "Automatisch (enige account)",
  title: "Titel",
  days: "Dagen vooruit",
  maxItems: "Maximum aantal items",
  showIdeas: "Ideeën tonen (ongeplande plaatsen)",
  showTransport: "Vluchten en treinen tonen",
  themeMode: "Kaartthema",
  themeAuto: "Volg het thema",
  themeLight: "Licht",
  themeDark: "Donker",
  people: "Personen op de kaart",
  editorHelp:
    "De kaart vindt haar entiteiten via het TREK-apparaat. Als je de titeltekst wist, wordt de kop verborgen. De kaarten zijn alleen-lezen.",
  dashboardTitle: "Reizen",
  statistics: "Statistieken",
  calendar: "Agenda",
  strategyName: "TREK",
  strategyDescription:
    "Reizen, een reiskaart, boekingen, inpakken en reisstatistieken voor elk TREK-account.",
};

export function language(hass?: Pick<HomeAssistant, "language" | "locale">) {
  const lang = hass?.locale?.language ?? hass?.language ?? navigatorLanguage();
  return lang.toLowerCase().startsWith("nl") ? "nl" : "en";
}

function navigatorLanguage(): string {
  return globalThis.navigator?.language || "en";
}

export function strings(
  hass?: Pick<HomeAssistant, "language" | "locale">,
): Strings {
  return language(hass) === "nl" ? nl : en;
}
