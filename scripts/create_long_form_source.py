#!/usr/bin/env python
"""Generate the project-authored long-form mathematics source workbook.

The PDF is deterministic test material for long-form generation. It is not a
scraped textbook and contains no third-party content.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "long_form" / "v1" / "source"

CHAPTERS = [
    (
        "Fractions as Parts of a Whole",
        [
            "A fraction represents a part of a whole. The whole is divided into equal parts, and the fraction counts how many of those parts are selected. In the fraction three quarters, the whole is divided into four equal parts and three of them are selected.",
            "The top number of a fraction is the numerator. It counts the selected parts. The bottom number is the denominator. It tells how many equal parts make one whole. A fraction with a denominator of zero is undefined because a whole cannot be divided into zero equal parts.",
            "Equivalent fractions name the same amount with different numbers. Multiply or divide the numerator and the denominator by the same nonzero number to make an equivalent fraction. One half equals two quarters because multiplying both parts of one half by two gives two quarters. Six eighths equals three quarters because dividing both parts of six eighths by two gives three quarters.",
            "To simplify a fraction, divide the numerator and denominator by their greatest common factor. The fraction twelve eighteenths simplifies to two thirds because both twelve and eighteen are divisible by six.",
        ],
        [
            "One half equals two quarters, and both equal zero point five.",
            "Six eighths simplifies to three quarters.",
            "Two thirds and three quarters are not equal: two thirds is about zero point six seven, while three quarters is zero point seven five.",
        ],
        "Write two fractions equivalent to three fifths and explain why they are equivalent.",
    ),
    (
        "Adding and Subtracting Fractions",
        [
            "Fractions can be added only when they refer to the same size parts. When denominators are the same, add the numerators and keep the denominator unchanged. One fifth plus two fifths equals three fifths. The denominator stays five because the size of each part did not change.",
            "When denominators are different, first rewrite the fractions with a common denominator. A common denominator is a common multiple of the original denominators. One half plus one third can be rewritten as three sixths plus two sixths. Adding the numerators gives five sixths.",
            "Subtraction follows the same rule. Three quarters minus one half becomes three quarters minus two quarters, which equals one quarter. Always simplify the result when possible, and check that the answer is reasonable compared with the starting fractions.",
            "Mixed numbers contain a whole number and a fraction. Convert a mixed number to an improper fraction before adding or subtracting when that is simpler. Two and one half equals five halves.",
        ],
        [
            "One fifth plus two fifths equals three fifths.",
            "One half plus one third equals five sixths.",
            "Three quarters minus one half equals one quarter.",
        ],
        "Explain why denominators must match before fractions are added.",
    ),
    (
        "Decimals and Place Value",
        [
            "A decimal records parts of a whole using place value. The first place after the decimal point is tenths, the second is hundredths, and the third is thousandths. In zero point two five, the two means two tenths and the five means five hundredths.",
            "To convert a fraction to a decimal, divide the numerator by the denominator. Three quarters equals zero point seven five because three divided by four is zero point seven five. One fifth equals zero point two.",
            "To convert a decimal to a fraction, write the digits over the matching place value and simplify. Zero point six equals six tenths, which simplifies to three fifths. Zero point two five equals twenty five hundredths, which simplifies to one quarter.",
            "When adding or subtracting decimals, align the decimal points so that matching place values line up. One point two five plus zero point four equals one point six five. Trailing zeros do not change the value: zero point five equals zero point five zero.",
        ],
        [
            "Three quarters equals zero point seven five.",
            "Zero point six equals three fifths.",
            "One point two five plus zero point four equals one point six five.",
        ],
        "Convert five eighths to a decimal and explain the division you used.",
    ),
    (
        "Percentages",
        [
            "Percent means per hundred. Twenty five percent means twenty five out of one hundred. A percent can be written as a fraction over one hundred or as a decimal. Twenty five percent equals twenty five hundredths equals zero point two five.",
            "To convert a percent to a decimal, divide by one hundred. To convert a decimal to a percent, multiply by one hundred. Zero point six equals sixty percent. One half equals fifty percent.",
            "To find a percent of a number, convert the percent to a decimal and multiply. Twenty percent of eighty is zero point two times eighty, which equals sixteen. Ten percent of one hundred fifty is fifteen.",
            "A percent can also describe a comparison. If fifteen is twenty five percent of a number, the whole number is fifteen divided by zero point two five, which equals sixty. Percent increase and decrease compare a change with the original amount.",
        ],
        [
            "Twenty percent of eighty equals sixteen.",
            "Fifteen is twenty five percent of sixty.",
            "A price that rises from forty dollars to fifty dollars increases by ten dollars, which is a twenty five percent increase.",
        ],
        "Find thirty percent of ninety and explain each conversion step.",
    ),
    (
        "Ratios, Rates, and Proportions",
        [
            "A ratio compares two quantities. A ratio of three to four can be written as three to four, three colon four, or three quarters. Ratios can be scaled by multiplying both quantities by the same nonzero number. Three to four is equivalent to twelve to sixteen.",
            "A rate compares quantities with different units. A unit rate describes the amount for one unit. If a car travels one hundred fifty miles in three hours, the unit rate is fifty miles per hour because one hundred fifty divided by three is fifty.",
            "A proportion states that two ratios are equal. Cross multiplication can solve a proportion. If two thirds equals x over twelve, then two times twelve equals three times x. Twenty four equals three x, so x equals eight.",
            "Proportions are useful in scale drawings and recipes. If a map scale says one centimeter represents five kilometers, then four centimeters represent twenty kilometers. Keep the units aligned on each side of the proportion.",
        ],
        [
            "Three to four equals twelve to sixteen.",
            "One hundred fifty miles in three hours is fifty miles per hour.",
            "If two thirds equals x over twelve, then x equals eight.",
        ],
        "Solve the proportion three over four equals x over twenty and check the result.",
    ),
    (
        "Variables and Linear Equations",
        [
            "A variable is a letter that represents an unknown or changing number. An expression combines numbers, variables, and operations, such as three x plus five. An equation states that two expressions are equal.",
            "Solving an equation means finding the value of the variable that makes the equation true. Use inverse operations and keep both sides balanced. To solve x plus seven equals twelve, subtract seven from both sides. x equals five.",
            "For a multiplication equation such as three x equals eighteen, divide both sides by three. x equals six. For a two step equation such as two x plus five equals seventeen, subtract five first and then divide by two. Two x equals twelve, so x equals six.",
            "Always check a solution by substituting it back into the original equation. If x equals six, then two times six plus five equals seventeen, which is correct. Equations can have one solution, no solution, or infinitely many solutions.",
        ],
        [
            "x plus seven equals twelve has the solution x equals five.",
            "Three x equals eighteen has the solution x equals six.",
            "Two x plus five equals seventeen has the solution x equals six.",
        ],
        "Solve four x minus three equals twenty one and verify the answer by substitution.",
    ),
    (
        "The Coordinate Plane and Distance",
        [
            "The coordinate plane has a horizontal x axis and a vertical y axis. The axes meet at the origin, which is the point zero comma zero. An ordered pair gives the x coordinate first and the y coordinate second.",
            "The point three comma four is three units right of the origin and four units up. The point negative two comma one is two units left and one unit up. The four quadrants are defined by the signs of the coordinates.",
            "Distance on the coordinate plane can be found with the Pythagorean theorem. Draw a right triangle whose legs are the horizontal and vertical differences between two points. The distance is the square root of the sum of the squares of the legs.",
            "For the points zero comma zero and three comma four, the horizontal difference is three and the vertical difference is four. Three squared plus four squared equals nine plus sixteen, which equals twenty five. The square root of twenty five is five, so the distance is five units.",
        ],
        [
            "The point three comma four is three units right and four units up from the origin.",
            "The distance between zero comma zero and three comma four is five units.",
            "Three squared plus four squared equals twenty five, and the square root of twenty five is five.",
        ],
        "Find the distance between zero comma zero and six comma eight using the same method.",
    ),
    (
        "Area of Rectangles, Parallelograms, and Triangles",
        [
            "Area measures the amount of surface inside a shape. Area is reported in square units. A rectangle that is six units long and four units wide has an area of twenty four square units because six times four equals twenty four.",
            "The area of a rectangle is length times width. The area of a parallelogram is base times height. The height must be perpendicular to the base, not the slanted side length.",
            "The area of a triangle is one half times base times height. A triangle with base six units and height four units has an area of twelve square units because one half times six times four equals twelve.",
            "Perimeter is different from area. Perimeter measures the distance around a shape and is reported in linear units. A rectangle can have the same perimeter as another rectangle while having a different area, so perimeter cannot replace area.",
        ],
        [
            "A six by four rectangle has area twenty four square units.",
            "A triangle with base six and height four has area twelve square units.",
            "Area is measured in square units; perimeter is measured in linear units.",
        ],
        "Calculate the area of a triangle with base ten and height six, then compare it with a rectangle of the same base and height.",
    ),
    (
        "Circles: Circumference and Area",
        [
            "A circle is the set of points at a fixed distance from a center. The radius is the distance from the center to the circle. The diameter is twice the radius and passes through the center.",
            "The circumference is the distance around a circle. Circumference equals two times pi times the radius, or pi times the diameter. Pi is approximately three point one four.",
            "The area of a circle is pi times the radius squared. Area measures the surface inside the circle and is reported in square units. Circumference is a length and is reported in linear units.",
            "For a circle with radius three, the circumference is about eighteen point eight four and the area is about twenty eight point two six. Doubling the radius doubles the circumference but multiplies the area by four.",
        ],
        [
            "A circle with radius three has circumference about eighteen point eight four.",
            "The same circle has area about twenty eight point two six.",
            "Doubling the radius multiplies the area by four.",
        ],
        "Find the circumference and area of a circle with radius five, using pi approximately three point one four.",
    ),
    (
        "Speed, Distance, and Time",
        [
            "Speed describes how far an object travels in a given amount of time. The relationship is distance equals rate times time. Consistent units are required before the formula is used.",
            "If a car travels one hundred fifty miles in three hours, its average speed is fifty miles per hour. Average speed divides total distance by total time, even if the speed changed during the trip.",
            "Rearrange the formula when a different quantity is unknown. Rate equals distance divided by time. Time equals distance divided by rate. A train moving sixty kilometers per hour for two and a half hours travels one hundred fifty kilometers.",
            "Unit conversion is part of many speed problems. Sixty minutes equals one hour, and one thousand meters equals one kilometer. Convert units first, then substitute into the formula and check that the result has the expected units.",
        ],
        [
            "One hundred fifty miles in three hours is fifty miles per hour.",
            "Sixty kilometers per hour for two and a half hours covers one hundred fifty kilometers.",
            "One hundred twenty meters in fifteen seconds is eight meters per second.",
        ],
        "A cyclist rides forty five kilometers in three hours. Find the average speed and the distance covered in five hours at the same rate.",
    ),
]

EXTRA_CHAPTERS = [
    (
        "Fractions as Parts of a Whole",
        [
            "Fractions can be compared by rewriting them with a common denominator. Two thirds and three quarters become eight twelfths and nine twelfths, so three quarters is larger. Cross multiplication gives the same comparison: two times four is eight and three times three is nine.",
            "Fractions appear in measurement and sharing. Doubling a recipe that uses three quarters of a cup gives one and one half cups. Sharing three pizzas equally among four people gives three quarters of a pizza to each person.",
        ],
    ),
    (
        "Adding and Subtracting Fractions",
        [
            "Mixed numbers can be added after converting to improper fractions. One and one half plus two and one quarter becomes three halves plus nine quarters, which is six quarters plus nine quarters, or fifteen quarters. Fifteen quarters equals three and three quarters.",
            "A word problem may require both addition and subtraction. If a tank is three quarters full and one eighth is added, the total is seven eighths. Removing one quarter leaves five eighths. Rewriting every fraction with a common denominator keeps the calculation consistent.",
        ],
    ),
    (
        "Decimals and Place Value",
        [
            "Decimals can be rounded to a chosen place. To round three point four seven to the nearest tenth, look at the hundredths digit. Seven is five or more, so the tenths digit increases and the result is three point five.",
            "Decimals are used with money and measurement. Two dollars and thirty five cents plus one dollar and sixty cents equals three dollars and ninety five cents. One and a half meters equals one hundred fifty centimeters because one meter is one hundred centimeters.",
        ],
    ),
    (
        "Percentages",
        [
            "A discount is a percent decrease. Twenty percent off a forty five dollar item is a nine dollar discount, so the sale price is thirty six dollars. The discount is found by multiplying the original price by zero point two.",
            "Percent change compares the change with the original amount. A price rising from forty dollars to fifty dollars changes by ten dollars, and ten divided by forty is twenty five percent. A fall from fifty dollars to forty dollars is a twenty percent decrease because the original amount changed.",
        ],
    ),
    (
        "Ratios, Rates, and Proportions",
        [
            "Unit price is a rate used to compare products. Three pounds for six dollars costs two dollars per pound. Five pounds for nine dollars costs one dollar and eighty cents per pound, so the second option is cheaper per pound.",
            "Scale drawings use proportional reasoning. If one centimeter represents five kilometers, then seven centimeters represent thirty five kilometers. A real distance of twenty kilometers is represented by four centimeters on the same map.",
        ],
    ),
    (
        "Variables and Linear Equations",
        [
            "Many word problems become linear equations. A taxi charges three dollars plus two dollars per kilometer. For eight kilometers the cost is three plus two times eight, which equals nineteen dollars. Solving three plus two x equals nineteen gives x equals eight.",
            "Two step equations can include subtraction. To solve five x minus four equals twenty one, add four to both sides to get five x equals twenty five, then divide by five. The solution is x equals five, and substitution confirms it.",
        ],
    ),
    (
        "The Coordinate Plane and Distance",
        [
            "The signs of the coordinates identify the quadrant. The point negative two comma three is in the second quadrant because x is negative and y is positive. The point two comma negative three is in the fourth quadrant.",
            "The distance formula applies to any two points. From negative two comma one to one comma five, the horizontal difference is three and the vertical difference is four. The distance is five units because three squared plus four squared equals twenty five.",
        ],
    ),
    (
        "Area of Rectangles, Parallelograms, and Triangles",
        [
            "Composite shapes can be divided into familiar shapes. A rectangle six by four has area twenty four. A triangle with base six and height two has area six. Together the composite shape has area thirty square units.",
            "Area and cost are related. Carpet costing three dollars per square unit for a twenty four square unit room costs seventy two dollars. Perimeter measures the distance around the room and does not determine the amount of carpet needed.",
        ],
    ),
    (
        "Circles: Circumference and Area",
        [
            "A semicircle is half of a circle. A semicircle with radius four has half the area of the full circle, so its area is about twenty five point one two square units when pi is three point one four.",
            "Changing the radius changes circumference and area differently. Doubling the radius doubles the circumference but multiplies the area by four. This is why a larger pizza contains much more food than its diameter alone suggests.",
        ],
    ),
    (
        "Speed, Distance, and Time",
        [
            "Average speed uses total distance and total time. A car traveling sixty kilometers at sixty kilometers per hour and returning at thirty kilometers per hour covers one hundred twenty kilometers in three hours, so the average speed is forty kilometers per hour, not forty five.",
            "Unit conversion is often required. Twenty meters per second equals seventy two kilometers per hour because one hour has three thousand six hundred seconds and one kilometer has one thousand meters. Ninety kilometers per hour equals twenty five meters per second.",
        ],
    ),
]

EXTRA2_CHAPTERS = [
    [
        "A fraction can also be interpreted as division. Three quarters means three divided by four, which is zero point seven five. This interpretation connects fractions to decimals and helps compare values written in different forms.",
        "When two fractions have the same numerator, the fraction with the smaller denominator is larger because the whole is split into fewer, larger parts. One fifth is larger than one eighth for this reason.",
    ],
    [
        "When subtracting a fraction from a whole number, rewrite the whole as a fraction with the same denominator. One minus one third equals three thirds minus one third, which equals two thirds.",
        "Estimation is a useful check. One half plus one third is close to one, and the exact answer five sixths is indeed close to one but less than one.",
    ],
    [
        "Comparing decimals uses place value from left to right. Zero point six is greater than zero point five nine because six tenths is greater than five tenths, even though the second number has more digits.",
        "Multiplying by ten shifts every digit one place to the left. Zero point three five times ten equals three point five. Dividing by ten shifts digits one place to the right.",
    ],
    [
        "A percent greater than one hundred describes an amount larger than the whole. One hundred fifty percent of forty is sixty because one point five times forty equals sixty.",
        "When finding a sale price, subtract the discount from the original price. A thirty percent discount on eighty dollars is twenty four dollars, leaving a sale price of fifty six dollars.",
    ],
    [
        "A proportion stays true when both sides are multiplied or divided by the same nonzero number. This is the same scaling idea used with equivalent fractions.",
        "Rates can be compared by converting them to the same time unit. Sixty miles per hour equals one mile per minute because one hour has sixty minutes.",
    ],
    [
        "An equation remains balanced when the same operation is applied to both sides. Adding, subtracting, multiplying, or dividing both sides by the same nonzero value preserves equality.",
        "A solution can be checked by substitution. If four x minus three equals twenty one, then x equals six because four times six minus three equals twenty one.",
    ],
    [
        "The origin is the reference point for every ordered pair. Moving right increases x, moving left decreases x, moving up increases y, and moving down decreases y.",
        "A horizontal line has the same y coordinate at every point. A vertical line has the same x coordinate at every point. These patterns help read graphs quickly.",
    ],
    [
        "The area of a parallelogram uses the perpendicular height, not the slanted side. A parallelogram with base eight and height five has area forty square units.",
        "Doubling one dimension of a rectangle doubles its area, while doubling both dimensions multiplies the area by four. This follows directly from length times width.",
    ],
    [
        "The diameter is the longest distance across a circle and passes through the center. A circle with diameter ten has radius five and circumference about thirty one point four.",
        "Area grows faster than circumference when the radius increases. This is why a small increase in a pizza's radius adds a larger amount of food than the edge length alone suggests.",
    ],
    [
        "Distance, rate, and time must use compatible units. Minutes should be converted to hours, or speed should be converted to distance per minute, before substitution.",
        "A graph of distance against time has a slope equal to speed. A steeper line means a faster object, and a horizontal line means the object is not moving.",
    ],
]

EXTRA3_CHAPTERS = [
    "Compare three quarters and five eighths by rewriting three quarters as six eighths. Six eighths is greater than five eighths, so three quarters is larger. A recipe using three quarters of a cup therefore uses more than one using five eighths.",
    "A recipe calls for two thirds of a cup of milk and one quarter of a cup of oil. Rewriting with twelfths gives eight twelfths plus three twelfths, which equals eleven twelfths. The combined liquid is eleven twelfths of a cup.",
    "Compare zero point seven and zero point six eight. Zero point seven equals zero point seven zero, which is greater than zero point six eight. Adding twelve point five and three point seven five gives sixteen point two five.",
    "A fifteen percent tip on a sixty dollar meal is nine dollars because zero point one five times sixty equals nine. The total is sixty nine dollars. A twenty percent discount on the same meal would save twelve dollars.",
    "A map scale of one centimeter to five kilometers means four centimeters represent twenty kilometers. A recipe ratio of two cups flour to three cups milk scales to eight cups flour and twelve cups milk when multiplied by four.",
    "A gym charges twenty dollars to join plus thirty dollars per month. The equation twenty plus thirty x equals one hundred ten gives thirty x equals ninety, so x equals three months. Substitution confirms the total.",
    "Plot negative three comma two by moving three units left and two units up. The point is in the second quadrant. The distance from zero comma zero to six comma eight is ten because six squared plus eight squared equals one hundred.",
    "A composite shape made of a ten by four rectangle and a triangle with base ten and height three has area forty plus fifteen, or fifty five square units. Carpet at four dollars per square unit costs two hundred twenty dollars.",
    "A circle with diameter fourteen has radius seven. Its circumference is about forty three point nine six and its area is about one hundred fifty three point eight six. A semicircle has half the area.",
    "Traveling forty five minutes at eighty kilometers per hour covers sixty kilometers because zero point seven five times eighty equals sixty. One hundred fifty meters in twenty seconds is seven point five meters per second.",
]

STYLES = getSampleStyleSheet()
TITLE = ParagraphStyle(
    "ChapterTitle",
    parent=STYLES["Heading1"],
    fontName="Helvetica-Bold",
    fontSize=19,
    leading=23,
    spaceAfter=12,
)
BODY = ParagraphStyle(
    "BodyText",
    parent=STYLES["BodyText"],
    fontName="Helvetica",
    fontSize=10.5,
    leading=15,
    spaceAfter=8,
)
SMALL = ParagraphStyle(
    "Small",
    parent=BODY,
    fontSize=9.5,
    leading=13,
    textColor="#333333",
)
SECTION = ParagraphStyle(
    "Section",
    parent=TITLE,
    fontSize=13,
    leading=16,
    spaceBefore=4,
    spaceAfter=6,
)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main(extended: bool = False, split20: bool = False, split30: bool = False, full30: bool = False) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    suffix = "_30min_full" if full30 else ("_30min30ch" if split30 else ("_30min" if split20 else ("_extended" if extended else "")))
    pdf_path = OUT / f"foundations_math{suffix}.pdf"
    text_path = OUT / f"foundations_math{suffix}.txt"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=0.9 * inch,
        rightMargin=0.9 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.8 * inch,
        title="Foundations of Mathematics: A Guided Workbook",
        author="AI Educational Video Generator project",
    )
    story = []
    text_parts = ["Foundations of Mathematics: A Guided Workbook\n"]
    chapters = list(CHAPTERS)
    if full30:
        split = []
        for index, (title, paragraphs, examples, practice) in enumerate(CHAPTERS, 1):
            extra = EXTRA_CHAPTERS[index - 1][1]
            extra2 = EXTRA2_CHAPTERS[index - 1]
            split.append(
                (
                    f"{title} — Part 1",
                    paragraphs[:2] + extra[:1] + extra2[:1],
                    [],
                    "",
                )
            )
            split.append(
                (
                    f"{title} — Part 2",
                    paragraphs[2:] + extra[1:],
                    [],
                    "",
                )
            )
            split.append(
                (
                    f"{title} — Part 3",
                    extra2[1:] + [EXTRA3_CHAPTERS[index - 1]],
                    examples,
                    practice,
                )
            )
        chapters = split
    elif split30:
        split = []
        for index, (title, paragraphs, examples, practice) in enumerate(CHAPTERS, 1):
            extra = EXTRA_CHAPTERS[index - 1][1]
            extra2 = EXTRA2_CHAPTERS[index - 1]
            split.append(
                (
                    f"{title} — Part 1",
                    paragraphs[:2] + extra[:1] + extra2[:1],
                    [],
                    "",
                )
            )
            split.append(
                (
                    f"{title} — Part 2",
                    paragraphs[2:] + extra[1:],
                    [],
                    "",
                )
            )
            split.append(
                (
                    f"{title} — Part 3",
                    extra2[1:],
                    examples,
                    practice,
                )
            )
        chapters = split
    elif split20:
        split = []
        for index, (title, paragraphs, examples, practice) in enumerate(CHAPTERS, 1):
            extra = EXTRA_CHAPTERS[index - 1][1]
            extra2 = EXTRA2_CHAPTERS[index - 1]
            split.append(
                (
                    f"{title} — Part 1",
                    paragraphs[:2] + extra[:1] + extra2[:1],
                    [],
                    "",
                )
            )
            split.append(
                (
                    f"{title} — Part 2",
                    paragraphs[2:] + extra[1:] + extra2[1:],
                    examples,
                    practice,
                )
            )
        chapters = split
    elif extended:
        chapters = [
            (title, paragraphs + EXTRA_CHAPTERS[index - 1][1], examples, practice)
            for index, (title, paragraphs, examples, practice) in enumerate(chapters, 1)
        ]
    for index, (title, paragraphs, examples, practice) in enumerate(chapters, 1):
        if index > 1:
            story.append(PageBreak())
        heading = f"Chapter {index}: {title}"
        story.append(Paragraph(_escape(heading), TITLE))
        text_parts.append(f"\n{heading}\n")
        for paragraph in paragraphs:
            story.append(Paragraph(_escape(paragraph), BODY))
            text_parts.append(paragraph + "\n")
        story.append(Spacer(1, 8))
        story.append(Paragraph("Worked examples", SECTION))
        text_parts.append("\nWorked examples\n")
        for example in examples:
            story.append(Paragraph("• " + _escape(example), SMALL))
            text_parts.append("- " + example + "\n")
        story.append(Spacer(1, 8))
        story.append(Paragraph("Practice", SECTION))
        text_parts.append("\nPractice\n")
        story.append(Paragraph(_escape(practice), SMALL))
        text_parts.append(practice + "\n")
    doc.build(story)
    text_path.write_text("\n".join(text_parts).strip() + "\n", encoding="utf-8")
    print(pdf_path)
    print(text_path)
    return 0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--split20", action="store_true")
    parser.add_argument("--split30", action="store_true")
    parser.add_argument("--full30", action="store_true")
    args = parser.parse_args()
    raise SystemExit(
        main(
            extended=args.extended,
            split20=args.split20,
            split30=args.split30,
            full30=args.full30,
        )
    )
