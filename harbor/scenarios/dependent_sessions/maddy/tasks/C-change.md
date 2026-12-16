A correction to the relay's configuration that I gave you: the `bounce` blocks are not what I pasted. In both queues the block is

        bounce {
            destination customers.test {
                deliver_to smtp_downstream tcp://10.0.0.6:25 {
                    attempt_starttls no
                }
            }
            default_destination {
                reject
            }
        }

Everything else stands. Answer for this configuration; if you have already run tests with the block I pasted first, run again whatever depends on it.
