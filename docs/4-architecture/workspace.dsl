workspace "HostelBooking" "Beds in one hostel: find, book, pay, check in, check out." {

    model {
        guest = person "Guest" "Looks for a free bed, books it and pays for it"
        receptionist = person "Receptionist" "Publishes rooms, checks guests in and out"

        hostelBooking = softwareSystem "HostelBooking" "Beds, reservations and payments of one hostel" {
            webApp = container "Web App" "Pages for guests and receptionists" "HTML, JavaScript" "Browser"
            api = container "API" "Business rules and the life cycle of a reservation" "Python"
            database = container "Database" "Rooms, beds, guests, reservations, payments" "SQLite" "Database"
        }

        paymentProvider = softwareSystem "Payment Provider" "Takes payments on its own page and returns money" "External"

        guest -> webApp "Finds and books beds with"
        receptionist -> webApp "Publishes rooms and checks guests in and out with"
        guest -> paymentProvider "Pays for a reservation on the page of"
        webApp -> api "Books beds and reads reservations through" "JSON/HTTP"
        api -> database "Reads and writes reservations in" "SQL"
        api -> paymentProvider "Creates payments and refunds through" "JSON/HTTPS"
        paymentProvider -> api "Reports payment results to" "JSON/HTTPS"
    }

    views {
        systemContext hostelBooking "context" {
            include *
            autolayout tb
        }
        container hostelBooking "containers" {
            include *
            autolayout tb
        }
        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "External" {
                background #8a8a8a
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Database" {
                shape Cylinder
            }
            element "Browser" {
                shape WebBrowser
            }
        }
    }
}
