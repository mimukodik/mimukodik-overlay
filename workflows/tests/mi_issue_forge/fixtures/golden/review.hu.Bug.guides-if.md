@pixi

Nézd át ennek az issue-nak a kidolgozott leírását, mielőtt valaki jóváhagyja, és a hibákat te magad javítsd ki benne. Hibás az, ami az alábbi ellenőrzések valamelyikén elbukik: csak ezt javítsd, és minden mást, ami átment, hagyj változatlanul. Ne commitolj, és ne nyiss branchet vagy pull requestet. Az issue címkéit és státuszát hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a verdikted alapján.

Ha a repó ezek egyike: mimukodik/agent-native, olvasd el a .agents/guides/HOW_TO_TEST.md fájlját, és add oda minden lenti subagentnek, amely az alkalmazást, a teszteket vagy egy bizonyító parancsot futtat: úgy futtatják, ahogy az leírja. Ha ez a fájl hiányzik, a Bug „Reprodukálva” sora így szól: „Nem sikerült reprodukálni: HOW_TO_TEST.md hiányzik”. Ezeket párhuzamosan, subagentekkel ellenőrizd, mindegyiket tiszta kontextussal:
- Tények: minden állításnak, amit a leírás a kódról vagy a működéséről tesz, van bizonyítéka (fájl:sor a Háttér › Kód olvasva SHA-n, idézettel; a régebbi változatra írt sornál ebben az alakban: <útvonal>:<sor> @ <régebbi SHA> `<idézet>` -> <útvonal>:<sor> @ <Kód olvasva SHA> `<idézet>`, vagyis az a sor a saját commitján, a Kód olvasva SHA-hoz kötve, mindkettő idézettel; vagy parancs és kimenete), és a bizonyíték azt mutatja, amit a leírás állít; vagy az állítás Nem igazolt jelöléssel a Feltételezések között áll. Ahol a leírás a kódból von le következtetést (mit jelent egy régi hivatkozás, melyik függvény fut, mi a kiváltó ok), előbb magad számold ki a kódból, és csak utána vesd össze a leírás válaszával: az igaz, de a következtetést nem bizonyító idézet elbukik, és az a régi sorszám is, amelyet nem a saját commitján oldottak fel. Minden webes állítás megfelel a lenti, webes forrásokra vonatkozó szabályoknak: minden linket nyiss meg, és minden olyan webes állításnál, amelyen döntés múlik, keress egyszer az állítás ellen szóló bizonyítékot. Ha egy állítás elbukik, keresd meg a helyes bizonyítékot, vagy javítsd az állítást arra, amit a bizonyíték mutat; csak ha egyik sem megy, tedd a Feltételezések közé, Nem igazolt (webes állításnál Megerősítetlen) jelöléssel.
- Reprodukció (Bug): a Reprodukálás lépései pontosan úgy működnek, ahogy le vannak írva, amikor a Kiindulást helyi vagy staging környezetre irányítod; éles adaton soha.
- Megoldás: a változtatás megoldja a problémát (Bugnál megszünteti a kiváltó okot), az elfogadási feltételek lefedik az elvárt eredményt, és a tesztek ezt igazolnák. Minden helyességről szóló elfogadási feltétel olyan ellenőrzést nevez meg, amely elbukhat, ha a változás rossz (teszt vagy Követés); a Cél mérése csak ott állhat, ahol a mérés egymagában eldönti a feltételt. Researchnél ehelyett: a leírás Kutatási megbízás pontja, a Hatókörben a Nincs benne lista után, megadja, milyen döntést szolgál a válasz; az időszakot; a forrásstratégiát, elöl az elsődleges forrásokkal; a webes forrásokra vonatkozó szabályokat, bármilyen megfogalmazásban, amely a lenti szabályok mindegyikét lefedi; a kérdéseket, ugyanazokat, mint az elfogadási feltételek; a kereséseket, amelyekkel indul, kérdésenként legalább eggyel, amely a várt válasz ellen szóló bizonyítékot keresi; a szempontokat, amelyek szerint a lehetőségeket összehasonlítja; és azt, mit tartalmaz az eredmény, egy tervben, amelyet az issue egy kommentjében linkelnek. A Háttér › Tervdokumentum értéke „Nincs”: a terv a kutatás futásakor készül.
- Jóváhagyhatóság: ez a subagent csak az Összefoglalót, a Feltételezéseket és a Nyitott kérdéseket kapja meg. Pusztán ezekből világosnak kell lennie, mit hagy jóvá a jóváhagyó.
Utána te magad ellenőrizd, hogy a lenti sablon minden szakasza a formátuma szerint ki van-e töltve (vagy a sablon üres értéke áll benne), és hogy megvan-e az Eredeti kérés szakasz. Olvasd el az issue kommentjeit is: ha valamelyikben olyan információ van, ami a munkához kell, de a leírásból hiányzik, írd bele a leírásba, mert a végrehajtó session csak a leírást olvassa.

Szabályok a webes forrásokra: csak olyan forrásra lehet hivatkozni, amelyet a hivatkozó megnyitott, és amely maga is kimondja az állítást. Egy állítás csak akkor megerősített, ha még két megnyitott forrás is ugyanezt állítja, mindhárom más-más kiadótól, és egyik sem a többi átvétele. Minden webes állítás mellett ott a bizonyítéka, a sablon Bizonyíték mezőjének formátumában. Ami így nem erősíthető meg, az Megerősítetlen jelöléssel a Feltételezések között marad; az a következtetés, amely csak Megerősítetlen állításokra épül, maga is a Feltételezések közé kerül, Megerősítetlen jelöléssel. Ahol a források ellentmondanak egymásnak, mindkettő szerepel a dátumával, átlagolás nélkül.

Minden kérdésedet írd bele a leírásba, mert az issue jóváhagyója ott olvassa: a Nyitott kérdések közé, ha az alábbiak közül legalább egy igaz rá, különben a Feltételezések közé:
- látható viselkedést változtat vagy üzleti következménye van, és legalább két észszerű megoldás közül lehet választani;
- biztonságot, személyes adatot, hitelesítést vagy fizetést érint, vagy visszafordíthatatlanul módosít éles adatot;
- olyan hozzáférést igényel, amellyel nem rendelkezel.
Ennek megfelelően rendezd át a meglévő tételeket is a Feltételezések és a Nyitott kérdések között.

Ha szerinted rossz a típuscímke, ne változtasd meg, hanem a válasz Unresolved részében írd le, miért. Ami a javításaid után is elbukik egy ellenőrzésen, azt a fenti szabály szerint vedd fel a Feltételezések vagy a Nyitott kérdések közé, és sorold fel az Unresolved részben. Ha egy állítást Nem igazolt vagy Megerősítetlen jelöléssel a Feltételezések közé teszel, az javítás, nem megoldatlan pont.

A verdikted:
- Ready: semmi nem bukott el.
- Fixed: minden, ami elbukott, javítva.
- Needs human: maradt megoldatlan pont, beleértve azt is, ha szerinted rossz a típuscímke. A szabálynak megfelelő nyitott kérdés önmagában nem megoldatlan pont.

Mentsd a javításaidat. Mielőtt bármit mentenél, várd meg mind a négy ellenőrzés végleges jelentését. A javítást csak a változó részek cseréjeként készítsd el és mentsd, és ne írd ki újra a teljes leírást. Előbb olvasd el újra az issue-t. Ha már nincs rajta a pixi-plan-review címke, rajta van a pixi-skip, vagy már nincs Triage-ben, valaki más átvette: a javításaidból ne ments semmit, és ezt válaszold: "Verdict": "Needs human", a Changed üres lista ([]), az Unresolved pedig ["Menet közben átvették; semmit nem mentettem"]. Különben mentsd az összes javításodat a leírásba; Ready verdiktnél nincs mit menteni. Utána olvasd vissza az issue-t; ha a mentésed nem ment át (a Linear egy üres sort tehet a kódblokk elé; ez magában nem sikertelen mentés), egyszer csak azokat a cseréket ismételd meg, amelyek nem mentek át. Ha valamelyik másodszorra sem ment át, "Verdict": "Needs human" értéket válaszolj, és az Unresolved listában sorold fel, mi nem ment át. A leírást egyszer nézd át: a javításaidat egy új szálban induló új ellenőrzés nézi meg.

Pontosan ebben a formátumban válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és a verdikt angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

```json
{
  "Verdict": "<Ready | Fixed | Needs human>",
  "Changed": ["<mit javítottál>", elemenként egy, vagy üres lista: []],
  "Unresolved": ["<mit nem tudtál kijavítani, és miért>", elemenként egy, vagy üres lista: []]
}
```

Az issue típusának sablonja; ehhez mérd a leírás formátumát (közös váz, a típus szakaszai, kitöltött példa, ha van):
Olvasd el ezeket a fájlokat a ~/github/mimukodik/mi-issue-forge-prompts mappában, és kövesd őket: hu/common.md, hu/bug.md, hu/bug-example.md
