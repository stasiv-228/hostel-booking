# Lab 1 — Requirements

## Use case diagram

![Use case diagram of HostelBooking](use-case-diagram.svg)

Source: [use-case-diagram.puml](use-case-diagram.puml)

| Actor | Kind | What they want from the system |
|---|---|---|
| **Guest** | primary, a person | find a free bed for their dates, book it, cancel the reservation if plans change |
| **Receptionist** | primary, a person | check guests in and out, publish a room for booking |
| **Payment Provider** | supporting, an external system | the system uses it to take payments (UC2) and to return money (UC3) |

## Use case specification: UC2 Book Bed

| Field | Content |
|---|---|
| **Primary actor** | Guest |
| **Level** | user goal |
| **Precondition** | The guest is signed in. |
| **Success guarantee** | A reservation with the status *Confirmed* is stored for this guest, bed and dates; its payment is stored with the date when it was received. |

**Main success scenario**

1. Guest gives the check-in and check-out dates and chooses a bed from the list of free beds.
2. System shows the room, its amenities, the price per night and the total price.
3. Guest confirms the booking.
4. System checks that the check-in date is not in the past, that the check-out date is later than the check-in date, and that the bed has no other active reservation for these nights.
5. System stores the reservation with the status *PendingPayment* and creates a payment at the Payment Provider.
6. Guest pays the total price at the Payment Provider.
7. System receives the confirmation of the payment from the Payment Provider and changes the status of the reservation to *Confirmed*.
8. System shows the guest the confirmed reservation.

**Extensions**

- **4a.** The check-in date is in the past, or the check-out date is not later than the check-in date:
  System says what is wrong with the dates and stores nothing. The use case continues at step 1.
- **4b.** Somebody else has just booked the bed for these nights:
  System says so and stores nothing. The use case continues at step 1.
- **5a.** The Payment Provider does not answer:
  System cancels the reservation, releases the bed and asks the guest to try later. The use case ends.
- **6a.** The payment is declined:
  System keeps the reservation *PendingPayment*. The use case continues at step 6.
- **6b.** The guest has not paid within 15 minutes:
  System cancels the reservation and releases the bed. The use case ends.

**Terms used above.** *Active reservation* — *PendingPayment*, *Confirmed* or *CheckedIn*. *Free bed* — a bed without an
active reservation for any night between the check-in and check-out dates (the night of the check-out day does not
count). *Total price* — the number of nights times the room's price per night.
