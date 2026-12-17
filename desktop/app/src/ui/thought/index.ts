/**
 * The thought card's building blocks: the four cards System, Effects, Question and
 * Model are made of these. Look: src/styles/thought.css (classes "tc-*"), after the approved
 * mockups. See them all at ?thought-demo (dev only).
 *
 * No data is fetched here: every word and number comes from the screen.
 *
 *   <ThoughtCard title={…} note={…} dense?="question"|"model">   one card, fixed left of the stage
 *     <RowList ctl={useOneOpen()} label="Parts">     rows + what stands between them
 *       <RowItem id name summary trailing hint>      closed line or open panel (one open at a time)
 *         <FieldLine>                                a wrap-row of fields
 *           <Field label="Size"><NumberBox …/></Field> <Times/> <NumberBox label="…"/> <Segmented …/>
 *         </FieldLine>
 *         <InfoLine>… <Num>1,1 W/m·K</Num> … <InfoLink onClick>change it</InfoLink></InfoLine>
 *       </RowItem>
 *       <Divider/>
 *     </RowList>
 *     <Assumption>It is insulated: …</Assumption>
 *     <AddLine label="Add an effect"><AddButton onClick>Heating</AddButton> <PillMenu …/></AddLine>
 *   </ThoughtCard>
 */
import "../../styles/thought.css";

// ThoughtCard: title (large, light), note (one line), children, optional `aside` at the title's
// right and `footer`; dense="question" | "model" for those two cards (their compact small-window rules).
// It also aligns the shell's bottom row with the card (alignBottom, default true).
export { ThoughtCard, type ThoughtCardProps } from "./card";

// useOneOpen({ initial?, open?, onChange? }): the one-open controller (open, setOpen(id|null, focus),
//   toggle(id)); onChange is where a screen lights the open row's part on the stage.
// RowList ctl={…} label="…": the rows' container; Up/Down/Home/End move across every row inside
//   it (dividers, add lines may stand between), one Tab stop for all rows.
// RowItem id name summary trailing chevron hint: one row; children are the open body. Opening
//   focuses the first field, closing (Escape, Enter in a box, head click) returns focus to the line.
//   Without children it does not open: onActivate is called instead.
// Row / OpenRow: the two looks RowItem switches between, for a row outside a RowList.
// RowItem rename={{ text, commit, label }}: the open row's name changes in place (click on it, or F2).
export { useOneOpen, RowList, RowItem, Row, OpenRow, type OneOpen, type OneOpenOptions, type RowFocus, type RowItemProps, type RowProps, type OpenRowProps, type RowRename } from "./rows";

// FieldLine: a wrap-row of fields, bottoms aligned.
// Field label grow? full?: a label over one control; controls inside take the label as their name.
// NumberBox value unit units? onText(text, parsed) short? invalid? label?: number + unit, mono;
//   parsed by system/units.ts parseNumberWithUnit (a typed "12 cm" gives unit "cm").
// TextBox value onChange placeholder? trailing?: a line of text that fills its Field.
// Times: the "×" between size boxes. LineEnd: words at a field line's right end (an InfoLink).
export { FieldLine, Field, NumberBox, TextBox, Times, LineEnd, useFieldLabel, type NumberBoxProps, type TextBoxProps } from "./fields";

// Pill selected? plain? muted? pressed? onClick?: a quiet pill with a caret (plain: none). With
//   onClick or pressed it is a button, else a span (inside a closed row).
// PillSet: a wrap of toggle pills (pressed) for a set of parts.
// PillMenu value options onChange label?: a pill that opens its short list in place; keyboard.
// PillChecks values options onChange empty: a pill naming the chosen few that opens a checklist in place.
export { Pill, PillSet, PillMenu, PillChecks, type PillProps, type PillMenuProps, type PillChecksProps, type MenuOption } from "./pills";

// Segmented options value onChange: the 2-5 choice segment (radio group, arrows choose).
// Tiles items[{id,label,shape}] value onChange: the four shape tiles with their drawings.
// ChoiceGrid items value onChange columns=3: the face list.
// MethodList items[{id,title,detail,meta}] value onChange: how a physics is solved.
export { Segmented, Tiles, TileDrawing, ChoiceGrid, MethodList, type SegOption, type TileItem, type TileShape, type GridItem, type MethodItem } from "./choices";

// Assumption first?: dot + sentence. AddLine label? aside? tight?: the "+ x" line, AddButton each.
// InfoLine: the small grey line; Num: a mono number in it; InfoLink: an underlined in-place action.
// Divider: the hairline. Contract + ContractLine term: the model's "answers / rests on / will not say".
export { Assumption, AddLine, AddButton, InfoLine, Num, InfoLink, Divider, Contract, ContractLine } from "./text";

// MiniCurve points[{t,v}] startLabel endLabel peakLabel: the small time profile (white on a hairline).
// LimitBar min max limit sense start? labels: a limit on its bar, the failing side in --fail.
export { MiniCurve, LimitBar, type CurvePoint, type MiniCurveProps, type LimitBarProps } from "./graphs";
